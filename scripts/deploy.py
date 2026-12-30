from common import *
import urllib.request as http

KUBE = "infrastructure/kubernetes/"
OBS = "infrastructure/monitoring/"
HPA = KUBE + "hpa.yaml"
PROM = "prom/prometheus:v3.17.0"
GRAF = "grafana/grafana:13.0.16"


def load(*images):
    guard()
    for i in images:
        if not run("docker", "image", "ls", "-q", i):
            if i not in (GRAF, PROM):
                raise SystemExit("Run make build before make deploy")
            run("docker", "pull", i, show=True)
    if PROM in images:
        arch = {
            "aarch64": "arm64",
            "arm64": "arm64",
            "x86_64": "amd64",
            "amd64": "amd64",
        }[run("docker", "info", "--format", "{{.Architecture}}")]
        plat = "linux/" + arch
        for node in (CTX + "-server-0", CTX + "-agent-0", CTX + "-agent-1"):
            if not owned("container", node):
                raise SystemExit("Unexpected node")
            if all(
                i
                in run(
                    "docker", "exec", node, "ctr", "-n", "k8s.io", "images", "ls", "-q"
                )
                for i in images
            ):
                continue
            with sp.Popen(
                ["docker", "save", "--platform", plat, *images], stdout=sp.PIPE
            ) as proc:
                sp.run(
                    [
                        "docker",
                        "exec",
                        "-i",
                        node,
                        "ctr",
                        "-n",
                        "k8s.io",
                        "images",
                        "import",
                        "--platform",
                        plat,
                        "-",
                    ],
                    stdin=proc.stdout,
                    check=True,
                )
                if proc.wait():
                    raise RuntimeError("Image export failed")
        return
    run("k3d", "image", "import", "-m", "direct", "-c", NAME, *images, show=True)


def ip(name):
    if not owned("container", name):
        raise SystemExit("Missing lab container")
    return json.loads(run("docker", "inspect", name))[0]["NetworkSettings"]["Networks"][
        NET
    ]["IPAddress"]


def app():
    guard()
    load(
        "mtb-lab/backend:v1",
        "mtb-lab/backend:v2",
        "mtb-lab/frontend:v1",
        "mtb-lab/observer:v1",
    )
    c = secret()
    apply(
        dict(
            apiVersion="v1",
            kind="Secret",
            metadata=dict(name="runtime"),
            stringData=dict(
                DB="postgres://mtb_runtime:"
                + c["runtime"]
                + "@"
                + ip("mtb-lab-db")
                + "/mtb?sslmode=disable&pool_max_conns=8",
                S3=ip("mtb-lab-store") + ":8333",
                KEY=c["app_key"],
                SECRET=c["app_s3"],
            ),
        )
    )
    existed = k("get", "deployment", "backend", "--ignore-not-found")
    k("apply", "-f", KUBE + "app.yaml", show=True)
    if existed:
        k("rollout", "restart", "deployment/backend", "deployment/frontend")
    for name in ("backend", "frontend"):
        k("rollout", "status", "deployment/" + name, "--timeout=170s", show=True)
    retry(lambda: http.urlopen(URL + "/", timeout=4).status == 200, 150)
    print(k("get", "pods", "-o", "wide"))


def hpa():
    verify()
    retry(
        lambda: len(k("top", "pods", "-l", "app=backend", "--no-headers").splitlines())
        >= 2,
        90,
    )
    k("apply", "-f", HPA, show=True)


if __name__ == "__main__":
    app()
    hpa()
