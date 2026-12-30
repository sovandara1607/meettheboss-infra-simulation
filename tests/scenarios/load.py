from evidence import *
from deploy import hpa, HPA


def profile(peak, trial=False):
    levels = [n for n in [5, 25, 50, 100] if n <= peak]
    return [dict(duration="8s" if trial else "10s", target=n) for n in levels] + [
        dict(duration="32s" if trial else "40s", target=peak)
    ]


def runload(folder, auth, peak, stages, write_mode=False):
    folder.mkdir(exist_ok=True)
    env = dict(
        os.environ,
        SESSION=auth[0],
        SPACE=auth[1],
        PEAK=str(peak),
        PROFILE=json.dumps(stages),
        WRITES="yes" if write_mode else "no",
        K6_NO_USAGE_REPORT="true",
    )
    with (folder / "k6.log").open("w") as f:
        code = sp.call(
            [
                "k6",
                "run",
                "--quiet",
                "--summary-export",
                str(folder / "k6.json"),
                "--out",
                "json=" + str(folder / "raw.json.gz"),
                "tests/load/workload.js",
            ],
            env=env,
            stdout=f,
            stderr=f,
        )
    if not (folder / "k6.json").exists():
        raise RuntimeError("k6 failed, check " + str(folder / "k6.log"))
    m = json.loads((folder / "k6.json").read_text())["metrics"]
    d = m["http_req_duration"]
    return dict(
        avg_ms=d["avg"],
        p95_ms=d["p(95)"],
        p99_ms=d["p(99)"],
        rps=m["http_reqs"]["rate"],
        requests=m["http_reqs"]["count"],
        error_rate=m["http_req_failed"]["value"],
        exit=code,
    )


def scale_time(e):
    rows = list(csv.DictReader((e.dir / "resources.csv").open()))
    return next((float(r["seconds"]) for r in rows if int(r["ready"]) > 2), None)


def down():
    with Experiment(
        "05-down",
        "Measure return to two replicas",
        "How long does stabilization delay removal?",
        "Stop k6 and sample until desired and ready counts are two.",
        "Return to two within 180 seconds after observed scale-up.",
    ) as e:
        e.val["initial"] = len(ready())
        if e.val["initial"] <= 2:
            e.finish(
                "No extra replicas at start.",
                "There is no scale-down interval to measure.",
                "Not Executed",
            )
            return
        retry(
            lambda: len(ready()) == 2
            and resource("deploy", "backend")["spec"]["replicas"] == 2,
            90,
            2,
        )
        e.val["down_s"] = round(time.monotonic() - e.start, 2)
        e.finish(
            "Returned to two ready replicas.",
            "The 60 s stabilization window, recent utilization, sample delay and controller interval all affect elapsed time.",
        )


def load(peak, auto=False):
    verify()
    if auto:
        hpa()
        retry(lambda: len(ready()) == 2, 90)
    stages = profile(peak)
    with Experiment(
        "04-autoscaling" if auto else "load-" + str(peak),
        "Measure bounded workload",
        "Does observed CPU trigger new pods?",
        "Run the staged k6 mix including authorized creation.",
        "Observe actual scaling and error fraction below 2%.",
        profile=stages,
        peak=peak,
        writes=True,
    ) as e:
        e.val.update(runload(e.dir, login(), peak, stages, True))
        e.val["scale_s"] = scale_time(e)
        ok = e.val["exit"] == 0 and (not auto or e.val["scale_s"] is not None)
        e.finish(
            "First extra ready replica at " + str(e.val["scale_s"]) + " s.",
            "Scaling needs CPU above target for long enough. Database time and pod startup can dominate.",
            "Pass" if ok else "Partial",
        )
    if auto:
        down()


def noisy():
    verify()
    a, b = login(), login("owner@b.test")
    small = [dict(duration="30s", target=2)]
    busy = [dict(duration="5s", target=25), dict(duration="25s", target=50)]
    with Experiment(
        "11-neighbor",
        "Observe contention",
        "Does activity from A change B latency?",
        "Run B alone for 30 s, then repeat with A ramping to 50 VUs.",
        "Report B tail latency and errors under both conditions.",
        small=small,
        busy=busy,
    ) as e:
        e.val["baseline_B"] = runload(e.dir / "baseline-B", b, 2, small)
        from concurrent.futures import ThreadPoolExecutor

        with ThreadPoolExecutor(2) as pool:
            future = pool.submit(runload, e.dir / "busy-A", a, 50, busy)
            e.val["loaded_B"] = runload(e.dir / "loaded-B", b, 2, small)
            e.val["busy_A"] = future.result()
        delta = e.val["loaded_B"]["p95_ms"] - e.val["baseline_B"]["p95_ms"]
        e.finish(
            f"B p95 changed by {delta:.2f} ms.",
            "Shared CPU, ingress, pool and database remain possible contention points. One paired run cannot establish causation.",
            "Partial" if any(v["exit"] for v in e.val.values()) else "Pass",
        )


def benchmark():
    verify()
    a = login()
    stages = profile(100, True)
    base = api("GET", "reports", a).json()["counts"]["total"]

    def dataset():
        records = api("GET", "meetings", a).json()
        for record in records:
            record.pop("phase", None)
            record["participants"].sort()
        return hashlib.sha256(
            json.dumps(sorted(records, key=lambda x: x["id"]), sort_keys=True).encode()
        ).hexdigest()

    digest = dataset()
    group = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S")
    rows = []
    try:
        for i in range(3):
            for mode in ["fixed", "hpa"] if i != 1 else ["hpa", "fixed"]:
                k("delete", "hpa", "backend", "--ignore-not-found")
                k("scale", "deployment/backend", "--replicas=2")
                retry(lambda: len(snapshot()) == 2 and len(ready()) == 2, 60)
                assert all(x["image"].endswith(":v1") for x in snapshot().values())
                time.sleep(18)
                if mode == "hpa":
                    hpa()
                assert api("GET", "reports", a).json()["counts"]["total"] == base
                warm = runload(LAB / "warmup", a, 5, [dict(duration="8s", target=5)])
                assert warm["exit"] == 0
                with Experiment(
                    f"12-{group}-{mode}-{i + 1}",
                    "Compare fixed and elastic replicas",
                    "Does HPA improve this bounded read mix?",
                    "Same v1, workspace, five read routes, 8 s warm-up and 64 s measured stages. Reset replica count between runs.",
                    "Comparable latency, errors, throughput and resource histories.",
                    group=group,
                    mode=mode,
                    profile=stages,
                    meetings=base,
                    rows_sha256=digest,
                    warmup=warm,
                ) as e:
                    shutil.copytree(LAB / "warmup", e.dir / "warmup")
                    assert dataset() == digest, "Meeting list changed"
                    e.val.update(runload(e.dir, a, 100, stages))
                    assert dataset() == digest, (
                        "Meeting list changed during measurement"
                    )
                    e.val["scale_s"] = scale_time(e)
                    e.finish(
                        f"{mode} run {i + 1} served {e.val['requests']} requests.",
                        "Closed-loop clients slow down under contention. Compare paired runs and resource use, including the scale-up delay.",
                        "Pass" if e.val["exit"] == 0 else "Partial",
                    )
                rows.append(
                    dict(
                        mode=mode,
                        rep=i + 1,
                        **{
                            k: v["mean"] if isinstance(v, dict) else v
                            for k, v in e.val.items()
                        },
                    )
                )
                with Path("results/" + group + "-comparison.csv").open("w") as f:
                    w = csv.DictWriter(f, fieldnames=rows[0])
                    w.writeheader()
                    w.writerows(rows)
    finally:
        hpa()


if __name__ == "__main__":
    arg = sys.argv[1]
    if arg == "benchmark":
        benchmark()
    elif arg == "noisy":
        noisy()
    else:
        load({"light": 5, "medium": 25, "heavy": 100, "auto": 100}[arg], arg == "auto")
