from common import *
from setup import tools


def cluster():
    local()
    tools()
    if not owned("network", NET):
        raise SystemExit("Run make setup")
    if not owned("container", CTX + "-server-0"):
        if run("docker", "ps", "-a", "--filter", "name=^/" + CTX + "-", "-q"):
            raise SystemExit("Check existing k3d names")
        for port in (18080, 16443):
            with socket.socket() as s:
                s.bind(("127.0.0.1", port))
        run(
            "k3d",
            "cluster",
            "create",
            NAME,
            "-i",
            "rancher/k3s:v1.36.8-k3s1",
            "--network",
            NET,
            "--agents",
            "2",
            "--runtime-label",
            "mtb.lab=" + secret()["id"] + "@all",
            "--api-port",
            "127.0.0.1:16443",
            "-p",
            "127.0.0.1:18080:80@loadbalancer",
            "--kubeconfig-update-default=false",
            "--kubeconfig-switch-context=false",
            "--timeout",
            "420s",
            show=True,
        )
    elif (
        run("docker", "inspect", "-f", "{{.State.Running}}", CTX + "-server-0")
        != "true"
    ):
        run("k3d", "cluster", "start", NAME, show=True)
    save(LAB / "config", run("k3d", "kubeconfig", "get", NAME) + "\n")
    guard()
    retry(lambda: k("get", "--raw=/readyz") == "ok")
    for ns in (APP, MON):
        apply(
            dict(
                apiVersion="v1",
                kind="Namespace",
                metadata=dict(name=ns, labels={"mtb.lab": secret()["id"]}),
            )
        )
    print(k("get", "nodes"))


if __name__ == "__main__":
    cluster()
