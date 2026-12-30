"""Render saved observations without contacting Kubernetes or generating load."""

from evidence import report
from pathlib import Path
from statistics import mean
from scaling_chart import chart
import csv, json

root = Path("results")
root.mkdir(exist_ok=True)
summary = [
    "# MeetTheBoss lab evidence",
    "Each link opens the procedure, expectation, observations and limitations for one run. Times are UTC. Raw measurements remain in the same directory.",
    "| Experiment | Status | Observation |",
    "|---|---|---|",
]
by_id = {}
for path in sorted(root.glob("*/summary.json")):
    s = json.loads(path.read_text())
    by_id[s["id"]] = (path.parent, s)
    report(path.parent)
    summary.append(
        f"| [{path.parent.name}]({path.parent.name}/README.md) | {s['status']} | {s['outcome'].replace('|', '/')} |"
    )
if chart(root, by_id):
    summary += [
        "",
        "## Scaling timeline",
        "",
        "![Observed replicas and CPU](scaling.svg)",
        "",
        "[Source measurements](scaling.csv)",
    ]
missing = [i for i in range(1, 13) if not any(k.startswith(f"{i:02d}-") for k in by_id)]
if missing:
    summary += [
        "",
        "Not executed or no saved evidence for " + ", ".join(map(str, missing)),
    ]
metrics = {
    "avg_ms": "Mean ms",
    "p95_ms": "P95 ms",
    "p99_ms": "P99 ms",
    "rps": "Req/s",
    "error_rate": "Error fraction",
    "cpu_m": "mCPU",
    "memory_mib": "MiB",
    "ready": "Ready",
    "scale_s": "Scale s",
}


def avg(rows, key):
    samples = [float(row[key]) for row in rows if row.get(key)]
    return mean(samples) if samples else None


def fmt(n):
    return f"{n:,.2f}" if n is not None else "—"


def table(rows):
    names = ["Mode", *metrics.values()]
    text = ["| " + " | ".join(names) + " |", "|" + ("---|" * len(names))]
    for name, values in rows:
        text.append(
            "| "
            + name
            + " | "
            + " | ".join(fmt(avg(values, m)) for m in metrics)
            + " |"
        )
    return text


charts = []
for file in sorted(root.glob("*-comparison.csv")):
    rows = list(csv.DictReader(file.open()))
    if not rows:
        continue
    groups = [
        (name, [r for r in rows if r["mode"] == name]) for name in ["fixed", "hpa"]
    ]
    summary += [
        "",
        f"## Paired comparison {file.stem.split('-')[0]}",
        "",
        f"[{len(rows)} measured trials]({file.name}) · arithmetic means of individual runs. Quantiles are means of run quantiles. CPU and memory are sampled backend totals. A dash means no measured value.",
        "",
    ]
    summary += (
        table(groups) + [""] + table([(r["mode"] + " " + r["rep"], [r]) for r in rows])
    )
    if any(not g for _, g in groups):
        continue
    if len(rows) != 6:
        summary += ["", "Partial series. Complete all three pairs before comparing."]
    summary += [
        "",
        "Scale time measures the first sample above two ready pods. A fixed deployment has no such event. Observations include startup lag, sampling delay and client contention on one computer.",
    ]
    charts = []
    for key in ["rps", "p95_ms", "p99_ms", "cpu_m", "memory_mib", "ready"]:
        values = [avg(g, key) for _, g in groups]
        if None in values:
            continue
        bars = []
        for (name, _), value in zip(groups, values):
            width = 100 * value / max(max(values), 0.001)
            bars.append(
                f'<div class="bar {name}"><span>{name.upper()}</span><div><i style="width:{width:.2f}%"></i></div><b>{fmt(value)}</b></div>'
            )
        charts.append(
            f"<section><strong>{metrics[key]}</strong>{''.join(bars)}</section>"
        )
    summary += ["", "[Open the comparison chart](comparison.html)"]
if charts:
    html = """<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Measured backend performance</title>
<style>body{margin:0;color:var(--foreground,#203532);font:14px/1.45 var(--font-sans,system-ui)}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(270px,100%),1fr));gap:14px 25px}section{padding-top:10px;border-top:1px solid var(--border,#ccd6d2)}.bar{display:grid;grid-template-columns:42px 1fr 64px;align-items:center;gap:8px;margin-top:6px;font-size:12px;font-variant-numeric:tabular-nums}.bar div{background:var(--secondary,#e6eceb)}i{display:block;height:12px;background:var(--chart-2,#436890)}.hpa i{background:var(--chart-1,#1c8569)}b{text-align:right}p{font-size:12px;color:var(--muted-foreground,#687470)}</style></head><body>"""
    html += (
        f"<strong>Two fixed replicas vs. autoscaling</strong><p>Average of {len(groups[0][1])} fixed and {len(groups[1][1])} HPA runs · 64 seconds per run · 100 peak virtual users</p><main>"
        + "".join(charts)
        + "</main><p>Each panel starts at zero and uses its own scale. CPU and memory sum reporting API pods. P95 and P99 are averages of run percentiles.</p></body></html>"
    )
    (root / "comparison.html").write_text(html)
(root / "README.md").write_text("\n".join(summary) + "\n")
print("Wrote", root / "README.md")
