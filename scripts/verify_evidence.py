"""Check complete exports from disk. No requests, mutations or cluster credentials."""

from pathlib import Path
import gzip, json, math, statistics, collections, hashlib, csv

root = Path("results")


def percentile(values, p):
    position = p * (len(values) - 1)
    i = math.floor(position)
    return values[i] + (values[min(i + 1, len(values) - 1)] - values[i]) * (
        position - i
    )


def verify(raw):
    durations = []
    count = 0
    errors = 0
    flags = 0
    routes = collections.Counter()
    with gzip.open(raw, "rb") as src:
        for line in src:
            if not any(
                name in line
                for name in (
                    b'"http_req_duration"',
                    b'"http_reqs"',
                    b'"http_req_failed"',
                )
            ):
                continue
            v = json.loads(line)
            if v["type"] != "Point":
                continue
            data = v["data"]
            if v["metric"] == "http_req_duration":
                durations.append(data["value"])
                url = data["tags"]["url"]
                assert url.startswith("http://127.0.0.1:18080/api/")
                routes[data["tags"]["method"] + " " + url.split("/api/")[1]] += 1
            if v["metric"] == "http_reqs":
                count += data["value"]
            if v["metric"] == "http_req_failed":
                flags += 1
                errors += data["value"]
    durations.sort()
    metrics = json.loads((raw.parent / "k6.json").read_text())["metrics"]
    assert count == len(durations) == flags == metrics["http_reqs"]["count"], raw
    derived = {
        "avg": statistics.fmean(durations),
        "p(95)": percentile(durations, 0.95),
        "p(99)": percentile(durations, 0.99),
    }
    for key, value in derived.items():
        assert math.isclose(value, metrics["http_req_duration"][key], abs_tol=1e-6), (
            raw,
            key,
            value,
            metrics["http_req_duration"][key],
        )
    assert math.isclose(
        errors / count, metrics["http_req_failed"]["value"], abs_tol=1e-8
    ), raw
    return dict(
        requests=count,
        failures=errors,
        ms=derived,
        routes=routes,
        sha256=hashlib.sha256(raw.read_bytes()).hexdigest(),
    )


checked = {}
groups = collections.defaultdict(list)
for result in sorted(root.glob("*/summary.json")):
    folder = result.parent
    for name in ("environment.json", "configuration.json", "events.json"):
        json.loads((folder / name).read_text())
    assert list(csv.DictReader((folder / "resources.csv").open())), folder
    for raw in folder.rglob("raw.json.gz"):
        checked[str(raw)] = verify(raw)
        print(raw, "verified", checked[str(raw)]["requests"], flush=True)
    cfg = json.loads((folder / "configuration.json").read_text())
    if "group" in cfg:
        groups[cfg["group"]].append(cfg)
for key, runs in groups.items():
    assert len(set(r["rows_sha256"] for r in runs)) == 1
    assert all(r["profile"] == runs[0]["profile"] for r in runs)
    print(
        key,
        "consistent dataset and profile",
        collections.Counter(r["mode"] for r in runs),
    )
(root / "raw-verification.json").write_text(json.dumps(checked, indent=2))
