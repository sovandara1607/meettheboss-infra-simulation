from pathlib import Path
import subprocess as sp, json, os, sys, time, platform, secrets, shutil, hashlib, socket

ORIGINAL = os.environ.copy()
ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
LAB = ROOT / ".lab"
LAB.mkdir(mode=0o700, exist_ok=True)
LAB.chmod(0o700)
(LAB / "bin").mkdir(exist_ok=True)
os.environ.update(
    PATH=str(LAB / "bin") + ":" + os.environ["PATH"], KUBECONFIG=str(LAB / "config")
)
NAME = "meettheboss-lab"
NET = "mtb-lab-private"
CTX = "k3d-" + NAME
APP = "mtb-app"
MON = "mtb-monitoring"
URL = "http://127.0.0.1:18080"


def run(*args, stdin=None, check=True, show=False, env=None):
    p = sp.run(
        args,
        text=True,
        input=stdin,
        stdout=None if show else sp.PIPE,
        stderr=None if show else sp.PIPE,
        env=env,
    )
    if check and p.returncode:
        raise RuntimeError(f"{args[:3]} failed: {(p.stderr or '')[-1000:]}")
    return (p.stdout or "").strip()


def local():
    # An explicit Docker context takes precedence over DOCKER_HOST.
    host = (not os.getenv("DOCKER_CONTEXT") and os.getenv("DOCKER_HOST")) or run(
        "docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"
    )
    if not host.startswith("unix:///"):
        raise SystemExit("Only local Docker Unix sockets allowed")
    run("docker", "info", "--format", "{{.ID}}")


def secret():
    return json.loads((LAB / "credentials.json").read_text())


def save(path, s):
    path.write_text(s)
    path.chmod(0o600)


def owned(kind, name):
    raw = run("docker", kind, "inspect", name, check=False)
    if not raw or raw == "[]":
        return False
    o = json.loads(raw)[0]
    if (o.get("Config", o).get("Labels") or {}).get("mtb.lab") != secret()["id"]:
        raise SystemExit("Unrelated resource " + name)
    return True


def sql(s, variables="", role="postgres"):
    local()
    if not owned("container", "mtb-lab-db"):
        raise RuntimeError("Run make setup")
    return run(
        "docker",
        "exec",
        "-i",
        "mtb-lab-db",
        "psql",
        "-XqAt",
        "-v",
        "ON_ERROR_STOP=1",
        "-U",
        role,
        "-d",
        "mtb",
        stdin=variables + "\n" + s,
    )


def retry(fn, count=60, delay=2):
    err = None
    for _ in range(count):
        try:
            value = fn()
            if value:
                return value
        except Exception as e:
            err = e
        time.sleep(delay)
    raise RuntimeError(f"Timeout waiting for {fn}: {err}")


def progress(n, note):
    f = Path("docs/implementation-plan.md")
    f.write_text(f.read_text().replace(f"[ ] {n}.", f"[x] {n}.") + "\n" + note + "\n")


def guard():
    local()
    if not owned("container", CTX + "-server-0") or not owned("network", NET):
        raise SystemExit("No owned cluster")
    for suffix in ("-agent-0", "-agent-1"):
        if not owned("container", CTX + suffix):
            raise SystemExit("Expected dedicated worker")
    if not (LAB / "config").is_file():
        raise SystemExit("Missing isolated kubeconfig")
    if (
        run(
            "kubectl",
            "--context",
            CTX,
            "config",
            "view",
            "--minify",
            "-o",
            "jsonpath={.clusters[0].cluster.server}",
        )
        != "https://127.0.0.1:16443"
    ):
        raise SystemExit("External Kubernetes API rejected")


def k(*args, ns=APP, **kw):
    if ns not in (APP, MON, "kube-system"):
        raise SystemExit("Invalid namespace")
    return run(
        "kubectl",
        "--kubeconfig",
        str(LAB / "config"),
        "--context",
        CTX,
        "--request-timeout=180s",
        "-n",
        ns,
        *args,
        **kw,
    )


def resource(*args, ns=APP):
    return json.loads(k("get", *args, "-o", "json", ns=ns))


def verify():
    guard()
    if (
        resource("namespace", APP)["metadata"]["labels"].get("mtb.lab")
        != secret()["id"]
    ):
        raise SystemExit("Unknown namespace")
    if (
        resource("namespace", MON)["metadata"]["labels"].get("mtb.lab")
        != secret()["id"]
    ):
        raise SystemExit("Unknown monitoring namespace")
    if run("docker", "port", CTX + "-serverlb", "80/tcp") != "127.0.0.1:18080":
        raise SystemExit("Unexpected ingress mapping")
    d = resource("deploy", "backend")
    if d["spec"]["selector"]["matchLabels"] != {"app": "backend"} or not d["spec"][
        "template"
    ]["spec"]["containers"][0]["image"].startswith("mtb-lab/backend:"):
        raise SystemExit("Unexpected deployment")


def apply(obj, ns=APP):
    k("apply", "-f", "-", stdin=json.dumps(obj), ns=ns)
