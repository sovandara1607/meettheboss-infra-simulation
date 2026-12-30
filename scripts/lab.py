from common import *
from setup import tools, storage, seed, attachments
from cluster import cluster
from build import build, binary
from deploy import app, hpa
from monitor import monitor


def setup():
    tools()
    storage()
    if not (LAB / "seeded").exists():
        seed_all()
    else:
        retry(
            lambda: run(
                "docker",
                "exec",
                "mtb-lab-store",
                "wget",
                "-q",
                "-O",
                "-",
                "http://127.0.0.1:9333/cluster/status",
            ),
            30,
            1,
        )


def seed_all():
    seed()
    binary("seed")
    retry(lambda: (attachments() or True), 6, 4)
    (LAB / "seeded").touch()


def deploy():
    app()
    hpa()
    monitor()
    urls()


def start():
    setup()
    cluster()
    build()
    deploy()


def stop():
    guard()
    for name in ("mtb-lab-db", "mtb-lab-store"):
        if not owned("container", name):
            raise SystemExit("Missing lab service")
    run("k3d", "cluster", "stop", NAME, show=True)
    run("docker", "stop", "mtb-lab-db", "mtb-lab-store", show=True)


def restore_workers():
    guard()
    for node in (CTX + "-agent-0", CTX + "-agent-1"):
        if run("docker", "inspect", "-f", "{{.State.Running}}", node) != "true":
            run("k3d", "node", "start", node, show=True)
    k("wait", "--for=condition=Ready", "nodes", "--all", "--timeout=120s", show=True)


def restart():
    stop()
    start()


def cleanup():
    local()
    if os.getenv("CONFIRM") != "DELETE-meettheboss-lab":
        raise SystemExit(
            "Data preserved. To erase this lab use make cleanup CONFIRM=DELETE-meettheboss-lab"
        )
    if owned("container", CTX + "-server-0"):
        guard()
        run("k3d", "cluster", "delete", NAME, show=True)
    for name in ("mtb-lab-store", "mtb-lab-db"):
        if owned("container", name):
            run("docker", "rm", "-f", name, show=True)
        if owned("volume", name + "-data"):
            run("docker", "volume", "rm", name + "-data", show=True)
    if owned("network", NET):
        run("docker", "network", "rm", NET, show=True)
    for filename in ("config", "credentials.json", "s3.json", "seeded"):
        (LAB / filename).unlink(missing_ok=True)


def urls():
    routes = ["/", "/register/", "/mobile/", "/infra/"]
    if os.getenv("LIGHT") != "1":
        routes.append("/grafana/")
    for route in routes:
        print(URL + route)


def accounts():
    print("Lab only. owner@a.test, owner@b.test, owner@c.test or admin@lab.test")
    print("Demo password", secret()["demo"])
    print("Grafana admin", secret()["grafana"])


def status():
    guard()
    print(k("get", "nodes"))
    for ns in (APP, MON):
        print(k("get", "pods,hpa,ingress", ns=ns))
    print(k("top", "pods", check=False))
    print(
        run(
            "docker",
            "ps",
            "-a",
            "--filter",
            "network=" + NET,
            "--format",
            "{{.Names}} {{.Status}}",
        )
    )


def logs():
    verify()
    k("logs", "-l", "app=backend", "--prefix", "--tail=60", show=True)


def doctor():
    print(
        platform.platform(),
        platform.machine(),
        os.cpu_count(),
        "CPUs",
        shutil.disk_usage(".").free // 2**30,
        "GiB disk free",
    )
    for tool, args in {
        "docker": ["--version"],
        "podman": ["--version"],
        "kubectl": ["version", "--client"],
        "k3d": ["version"],
        "go": ["version"],
        "node": ["-v"],
        "npm": ["-v"],
        "k6": ["version"],
        "helm": ["version"],
        "fish": ["--version"],
        "python3": ["--version"],
        "getenforce": [],
        "firewall-cmd": ["--state"],
    }.items():
        print(tool, run(tool, *args, check=False) if shutil.which(tool) else "absent")
    if sys.platform == "darwin":
        print(run("sysctl", "hw.memsize", "kern.hv_support"))
        print(run("memory_pressure", "-Q"))
        print(
            run("/usr/libexec/ApplicationFirewall/socketfilterfw", "--getglobalstate")
        )
        print(run("lsof", "-nP", "-iTCP", "-sTCP:LISTEN", check=False))
    else:
        for cmd in [
            ["free", "-h"],
            ["lscpu"],
            ["ss", "-lnt"],
            ["firewall-cmd", "--list-all"],
        ]:
            if shutil.which(cmd[0]):
                print(run(*cmd, check=False))
    if shutil.which("kubectl"):
        print(run("kubectl", "config", "get-contexts", env=ORIGINAL, check=False))
    local()
    print(run("docker", "info", "--format", "{{.NCPU}} CPUs {{.MemTotal}} bytes"))
    print(run("docker", "ps", "-a", "--format", "{{.Names}} {{.Status}} {{.Ports}}"))
    print(run("docker", "network", "ls"))


def gotest():
    verify()
    print(sql(Path("backend/tests/isolation.sql").read_text()))
    arch = {"aarch64": "arm64", "arm64": "arm64", "x86_64": "amd64", "amd64": "amd64"}[
        run("docker", "info", "--format", "{{.Architecture}}")
    ]
    run(
        "go",
        "-C",
        "backend",
        "test",
        "-tags",
        "nomsgpack",
        "-c",
        "-o",
        "dist/tests",
        "./internal/app",
        env=dict(os.environ, GOOS="linux", GOARCH=arch, CGO_ENABLED="0"),
        show=True,
    )
    run(
        "docker",
        "build",
        "--provenance=false",
        "--build-arg",
        "BIN=tests",
        "-t",
        "mtb-lab/tests:v1",
        "backend",
    )
    env = dict(
        os.environ,
        TEST_PASSWORD=secrets.token_hex(16),
        TEST_DB="postgres://mtb_runtime:"
        + secret()["runtime"]
        + "@mtb-lab-db/mtb?sslmode=disable&pool_max_conns=1",
    )
    run(
        "docker",
        "run",
        "--rm",
        "--network",
        NET,
        "-e",
        "TEST_DB",
        "-e",
        "TEST_PASSWORD",
        "mtb-lab/tests:v1",
        "-test.v",
        env=env,
        show=True,
    )


if __name__ == "__main__":
    actions = [
        setup,
        cluster,
        build,
        deploy,
        start,
        stop,
        restart,
        restore_workers,
        cleanup,
        status,
        urls,
        accounts,
        doctor,
        logs,
        gotest,
        monitor,
        seed_all,
    ]
    {fn.__name__: fn for fn in actions}[sys.argv[1]]()
