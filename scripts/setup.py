from common import *


def tools():
    target = LAB / "bin/k3d"
    arch = {"x86_64": "amd64", "arm64": "arm64", "aarch64": "arm64"}[platform.machine()]
    kind = platform.system().lower() + "-" + arch
    hashes = {
        "darwin-arm64": "fe106541d5d0a3f18debcd4d432a16f8c0ce3e6ddc06f8fbb6f696a122313e00",
        "linux-arm64": "03cde5cf23e6e8e67de5a039ecf26e5b85aca82fba3e5d13dadf904cd218a250",
        "darwin-amd64": "b4aabc37534f95b9c764e7823f2df923f50d57600837aa60a06266cce47db732",
        "linux-amd64": "06d8f25bc3a971c4eb29e0ff08429b180402db0f4dec838c9eac427e296800a0",
    }
    if not target.exists():
        temp = target.with_suffix(".part")
        run(
            "curl",
            "--retry",
            "3",
            "-fsSL",
            "https://github.com/k3d-io/k3d/releases/download/v5.9.0/k3d-" + kind,
            "-o",
            str(temp),
        )
        if hashlib.sha256(temp.read_bytes()).hexdigest() != hashes[kind]:
            raise SystemExit("Invalid k3d checksum")
        temp.replace(target)
    if hashlib.sha256(target.read_bytes()).hexdigest() != hashes[kind]:
        raise SystemExit("Invalid k3d checksum")
    target.chmod(0o700)


def storage():
    local()
    if not (LAB / "credentials.json").exists():
        save(
            LAB / "credentials.json",
            json.dumps(
                {
                    k: secrets.token_hex(16)
                    for k in (
                        "id",
                        "migration",
                        "runtime",
                        "demo",
                        "key",
                        "s3",
                        "grafana",
                    )
                },
                indent=2,
            ),
        )
    c = secret()
    # Use a separate bucket-scoped identity for application pods.
    if "app_key" not in c:
        c.update(app_key=secrets.token_hex(16), app_s3=secrets.token_hex(16))
        save(LAB / "credentials.json", json.dumps(c, indent=2))
    label = ["--label", "mtb.lab=" + c["id"]]
    if not owned("network", NET):
        run("docker", "network", "create", *label, NET)
    iam = {
        "identities": [
            {
                "name": "runtime",
                "credentials": [{"accessKey": c["app_key"], "secretKey": c["app_s3"]}],
                "actions": ["Read:mtb-attachments", "Write:mtb-attachments"],
            },
            {
                "name": "lab",
                "credentials": [{"accessKey": c["key"], "secretKey": c["s3"]}],
                "actions": ["Admin", "Read", "Write", "List", "Tagging"],
            },
        ]
    }
    save(LAB / "s3.json", json.dumps(iam))
    for name, image, mount, opts, cmd in [
        (
            "mtb-lab-db",
            "postgres:18.7",
            "/var/lib/postgresql",
            ["-e", "POSTGRES_PASSWORD", "-e", "POSTGRES_DB=mtb"],
            ["-c", "shared_buffers=64MB"],
        ),
        (
            "mtb-lab-store",
            "chrislusf/seaweedfs:4.59",
            "/data",
            [],
            [
                "server",
                "-dir=/data",
                "-ip=mtb-lab-store",
                "-ip.bind=0.0.0.0",
                "-volume.max=4",
                "-master.volumeSizeLimitMB=256",
                "-s3",
                "-s3.config=/etc/mtb-s3.json",
            ],
        ),
    ]:
        vol = name + "-data"
        if not owned("volume", vol):
            run("docker", "volume", "create", *label, vol)
        if not owned("container", name):
            run(
                "docker",
                "create",
                *label,
                "--network",
                NET,
                "--name",
                name,
                "-v",
                vol + ":" + mount,
                *opts,
                image,
                *cmd,
                env=dict(os.environ, POSTGRES_PASSWORD=c["migration"]),
                show=True,
            )
        if (
            name.endswith("store")
            and run("docker", "inspect", "-f", "{{.State.Running}}", name) != "true"
        ):
            import io, tarfile

            buf = io.BytesIO()
            with tarfile.open(fileobj=buf, mode="w") as archive:
                item = tarfile.TarInfo("mtb-s3.json")
                item.uid = item.gid = 1000
                item.mode = 0o600
                content = (LAB / "s3.json").read_bytes()
                item.size = len(content)
                archive.addfile(item, io.BytesIO(content))
            sp.run(
                ["docker", "cp", "-a", "-", name + ":/etc/"],
                input=buf.getvalue(),
                check=True,
            )
        if run("docker", "inspect", "-f", "{{.State.Running}}", name) != "true":
            run("docker", "start", name)
    retry(
        lambda: run(
            "docker", "exec", "mtb-lab-db", "pg_isready", "-U", "postgres", "-d", "mtb"
        )
        and run(
            "docker",
            "exec",
            "mtb-lab-db",
            "pg_isready",
            "-h",
            "127.0.0.1",
            "-U",
            "postgres",
        )
    )
    if not sql("SELECT to_regclass('public.tenants')"):
        sql(
            Path("backend/migrations/001.sql").read_text(),
            "\\set runtime " + c["runtime"],
        )


def seed():
    sql(
        Path("backend/migrations/seed.sql").read_text(),
        "\\set demo " + secret()["demo"],
    )
    print(
        sql(
            "select name,(select count(*) from memberships where tenant_id=t.id),(select count(*) from meetings where tenant_id=t.id) from tenants t"
        )
    )
    for valid in (True, False):
        Path("sample-data/" + ("valid" if valid else "mixed") + ".csv").write_text(
            "title,start_time,end_time,location,description\nPlanning,2027-08-01T02:00:00Z,2027-08-01T03:00:00Z,A,Agenda\n"
            + (
                "Review,2027-08-02T02:00:00Z,2027-08-02T03:00:00Z,B,Report\n"
                if valid
                else "Planning,2027-08-01T02:00:00Z,2027-08-01T03:00:00Z,A,Duplicate\n,invalid,date,,\nBad date,invalid,date,,\n"
            )
        )


if __name__ == "__main__":
    tools()
    storage()
    seed()


def attachments():
    c = secret()
    env = dict(
        os.environ,
        DB="postgres://postgres:" + c["migration"] + "@mtb-lab-db/mtb?sslmode=disable",
        S3="mtb-lab-store:8333",
        KEY=c["key"],
        SECRET=c["s3"],
    )
    run(
        "docker",
        "run",
        "--rm",
        "--network",
        NET,
        "-e",
        "KEY",
        "-e",
        "SECRET",
        "-e",
        "DB",
        "-e",
        "S3",
        "mtb-lab/seed:v1",
        env=env,
        show=True,
    )
