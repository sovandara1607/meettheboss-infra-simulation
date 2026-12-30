from common import *


def binary(name, version="v1"):
    local()
    arch = {"arm64": "arm64", "amd64": "amd64", "x86_64": "amd64", "aarch64": "arm64"}[
        run("docker", "info", "--format", "{{.Architecture}}")
    ]
    frontend = name == "web"
    folder = "frontend" if frontend else "backend"
    tag = (
        "mtb-lab/"
        + {"server": "backend", "web": "frontend"}.get(name, name)
        + ":"
        + version
    )
    target = str(ROOT / folder / "dist" / name)
    run(
        "go",
        "-C",
        "backend",
        "build",
        "-tags",
        "nomsgpack",
        "-trimpath",
        "-ldflags",
        "-s -w -X mtb.local/lab/internal/app.Version=" + version,
        "-o",
        target,
        "./cmd/" + name,
        env=dict(os.environ, GOOS="linux", GOARCH=arch, CGO_ENABLED="0"),
        show=True,
    )
    run(
        "docker",
        "build",
        "--provenance=false",
        "--build-arg",
        "BIN=" + name,
        "-t",
        tag,
        folder,
    )
    print("Built", tag, flush=True)


def web():
    Path("frontend/public").mkdir(exist_ok=True)
    for p in Path("sample-data").glob("*.csv"):
        shutil.copy(p, "frontend/public")
    if not Path("frontend/node_modules/.bin/next").exists():
        run("npm", "--prefix", "frontend", "ci", "--no-audit", "--no-fund", show=True)
    run(
        "npm",
        "--prefix",
        "frontend",
        "run",
        "build",
        env=dict(os.environ, NEXT_TELEMETRY_DISABLED="1"),
        show=True,
    )
    binary("web")


def build():
    binary("server")
    binary("server", "v2")
    binary("observer")
    web()


if __name__ == "__main__":
    build()
