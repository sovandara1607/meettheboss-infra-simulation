from common import *
import csv, datetime as dt, traceback, threading, math, statistics
import requests


def stamp():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def write(path, data):
    path.write_text(json.dumps(data, indent=2))


def snapshot():
    rows = resource("pods", "-l", "app=backend")["items"]
    return {
        p["metadata"]["name"]: dict(
            node=p["spec"].get("nodeName"),
            image=p["spec"]["containers"][0]["image"],
            ready=any(
                c["type"] == "Ready" and c["status"] == "True"
                for c in p["status"].get("conditions", [])
            )
            and "deletionTimestamp" not in p["metadata"],
        )
        for p in rows
    }


def ready():
    return [p for p, v in snapshot().items() if v["ready"]]


def api(method, path, auth=None, status=200, **kw):
    h = (
        {}
        if not auth
        else {"Authorization": "Bearer " + auth[0], "X-Workspace": auth[1]}
    )
    res = requests.request(
        method, URL + "/api/" + path, headers=h, timeout=10, allow_redirects=False, **kw
    )
    if res.status_code != status:
        raise AssertionError(
            f"{method} {path} expected {status}, received {res.status_code} "
            + (res.text[:120] if res.status_code >= 400 else "")
        )
    return res


def login(email="owner@a.test"):
    t = api(
        "POST", "login", json={"email": email, "password": secret()["demo"]}
    ).json()["token"]
    u = api("GET", "me", (t, "")).json()
    return (
        t,
        next(
            (w["id"] for w in u["spaces"] if w["role"] == "owner"),
            u["spaces"][0]["id"] if u["spaces"] else "",
        ),
    )


def meeting(title):
    t = dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=1)
    return dict(
        title=title,
        start_time=t.isoformat(),
        end_time=(t + dt.timedelta(hours=1)).isoformat(),
        location="Lab",
    )


def register():
    t = time.monotonic()
    v = api(
        "POST",
        "register",
        json=dict(
            organization="Fourth Demo " + secrets.token_hex(3),
            kind="Other",
            email="owner-" + secrets.token_hex(8) + "@lab.test",
            name="Synthetic owner",
            password=secret()["demo"],
        ),
    ).json()
    return (v["token"], v["workspace"]), dict(
        server_ms=v["provision_ms"], client_ms=round((time.monotonic() - t) * 1000, 2)
    )


def env():
    commands = {
        "docker": ["docker", "version", "-f", "{{.Server.Version}}"],
        "k3d": ["k3d", "version"],
        "kubectl": ["kubectl", "version", "--client"],
        "k6": ["k6", "version"],
        "go": ["go", "version"],
        "node": ["node", "-v"],
        "vm": ["docker", "info", "--format", "{{.NCPU}} cores {{.MemTotal}} bytes"],
        "ram": ["sysctl", "-n", "hw.memsize"]
        if sys.platform == "darwin"
        else ["free", "-b"],
    }
    return dict(
        platform=platform.platform(),
        cores=os.cpu_count(),
        versions={
            k: run(*v, check=False) if shutil.which(v[0]) else None
            for k, v in commands.items()
        },
        cluster=k("get", "nodes"),
        images=run(
            "docker", "ps", "--filter", "network=" + NET, "--format", "{{.Image}}"
        ),
        app=snapshot(),
    )


def report(folder):
    s = json.loads((folder / "summary.json").read_text())
    entries = [
        ("Test ID", s["id"]),
        ("Test objective", s["objective"]),
        ("Related research question", s["question"]),
        (
            "Environment",
            "See environment.json and configuration.json in this directory. Single local Docker VM.",
        ),
        (
            "Preconditions",
            "Dedicated lab, synthetic users, v1 and shared storage. See starting pod inventory.",
        ),
        ("Procedure", s["procedure"]),
        ("Expected outcome", s["expected"]),
        ("Actual outcome", s["outcome"]),
        (
            "Measured values",
            "\n```json\n" + json.dumps(s["values"], indent=2) + "\n```",
        ),
        ("Status", s["status"]),
        ("Limitations", s["limits"]),
        ("Interpretation", s["interpretation"]),
    ]
    body = "\n\n".join("## " + a + "\n\n" + str(b) for a, b in entries)
    rows = list(csv.DictReader((folder / "resources.csv").open()))
    if rows:
        svg = [
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 780 440"><rect width="100%" height="100%" fill="white"/>'
        ]
        for j, (key, title) in enumerate(
            [
                ("ready", "Ready backend pods"),
                ("cpu_m", "Total backend CPU (m)"),
                ("memory_mib", "Total backend memory (MiB)"),
            ]
        ):
            points = [(float(r["seconds"]), float(r[key])) for r in rows if r[key]]
            if not points:
                continue
            top = max(y for x, y in points) or 1
            xy = [
                (
                    65 + 650 * x / max(1, float(rows[-1]["seconds"])),
                    125 + 135 * j - 85 * y / top,
                )
                for x, y in points
            ]
            line = " ".join(f"{x:.1f},{y:.1f}" for x, y in xy)
            svg.append(
                f'<g transform="translate(0 {135 * j})"><text x="65" y="20">{title}</text><text x="5" y="45">{top:.1f}</text><path d="M65 40V125H720" stroke="gray" fill="none"/><text x="30" y="125">0</text></g><polyline points="{line}" stroke="#11674d" stroke-width="2" fill="none"/>'
            )
            svg.extend(
                f'<circle cx="{x}" cy="{y}" r="2" fill="#11674d"/>' for x, y in xy
            )
        svg.append(
            f'<text x="65" y="425">0 to {rows[-1]["seconds"]} seconds after start</text></svg>'
        )
        (folder / "history.svg").write_text("".join(svg))
        body += "\n\n![Observed metrics](history.svg)"
    (folder / "README.md").write_text(body + "\n")


class Experiment:
    def __init__(self, name, objective, question, procedure, expected, **cfg):
        self.dir = Path("results") / (
            dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + "-" + name
        )
        self.dir.mkdir(parents=True)
        self.stop = threading.Event()
        self.val = {}
        self.cfg = cfg
        self.s = dict(
            id=name,
            objective=objective,
            question=question,
            procedure=procedure,
            expected=expected,
            status="Not Executed",
            values=self.val,
            limits="One shared laptop, synthetic traffic, samples every ~4 seconds. Metrics Server reports a trailing interval. No database failover.",
            interpretation="Interpret within this local run only.",
        )

    def __enter__(self):
        verify()
        write(self.dir / "environment.json", env())
        write(
            self.dir / "configuration.json",
            dict(
                self.cfg,
                hpa=k("get", "hpa", "-o", "json", check=False),
                deployment=resource("deploy", "backend")["spec"],
            ),
        )
        self.start = time.monotonic()
        self.s["start"] = stamp()
        print(self.dir, flush=True)
        self.th = threading.Thread(target=self.sample, daemon=True)
        self.th.start()
        return self

    def sample(self):
        with (self.dir / "resources.csv").open("w") as f:
            w = csv.writer(f)
            w.writerow(
                [
                    "seconds",
                    "timestamp",
                    "ready",
                    "desired",
                    "cpu_m",
                    "memory_mib",
                    "pods",
                    "endpoints",
                    "images",
                    "cpu_utilization_pct",
                    "reporting_pods",
                ]
            )
            while True:
                try:
                    t = round(time.monotonic() - self.start, 2)
                    pods = snapshot()
                    raw = k(
                        "top", "pods", "-l", "app=backend", "--no-headers", check=False
                    )
                    stats = [x.split() for x in raw.splitlines()]
                    cpu = sum(float(x[1].rstrip("m")) for x in stats) if stats else ""
                    mem = (
                        sum(float(x[2].removesuffix("Mi")) for x in stats)
                        if stats
                        else ""
                    )
                    desired = k(
                        "get", "deploy", "backend", "-o", "jsonpath={.spec.replicas}"
                    )
                    endpoints = k(
                        "get",
                        "endpointslices",
                        "-l",
                        "kubernetes.io/service-name=backend",
                        "-o",
                        "jsonpath={.items[*].endpoints[*].conditions.ready}",
                    )
                    w.writerow(
                        [
                            t,
                            stamp(),
                            sum(v["ready"] for v in pods.values()),
                            desired,
                            cpu,
                            mem,
                            " ".join(pods),
                            endpoints,
                            " ".join(v["image"] for v in pods.values()),
                            k(
                                "get",
                                "hpa",
                                "backend",
                                "--ignore-not-found",
                                "-o",
                                "jsonpath={.status.currentMetrics[0].resource.current.averageUtilization}",
                                check=False,
                            ),
                            len(stats),
                        ]
                    )
                    f.flush()
                    with (self.dir / "pods.jsonl").open("a") as p:
                        p.write(json.dumps(dict(seconds=t, pods=pods, top=raw)) + "\n")
                except Exception as e:
                    with (self.dir / "samples.log").open("a") as p:
                        print(e, file=p)
                if self.stop.wait(3):
                    break

    def finish(self, outcome, interpretation, status="Pass"):
        self.s.update(status=status, outcome=outcome, interpretation=interpretation)

    def __exit__(self, typ, err, tb):
        self.stop.set()
        self.th.join()
        self.s.update(end=stamp(), seconds=round(time.monotonic() - self.start, 3))
        if err:
            self.finish(
                str(err),
                "Check the failing assertion before drawing a conclusion.",
                "Fail",
            )
        self.s.setdefault("outcome", "No conclusion recorded")
        rows = list(csv.DictReader((self.dir / "resources.csv").open()))
        for key in ("ready", "cpu_m", "memory_mib"):
            a = [float(r[key]) for r in rows if r[key]]
            if a:
                self.val[key] = dict(mean=round(statistics.mean(a), 2), peak=max(a))
        write(self.dir / "summary.json", self.s)
        (self.dir / "events.json").write_text(
            k("get", "events", "-o", "json", check=False)
        )
        report(self.dir)
        print(self.s["status"], self.s["outcome"], flush=True)
