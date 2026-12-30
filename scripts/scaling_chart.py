"""Join separate load and cooldown records by UTC wall time for an offline figure."""

from datetime import datetime
import csv, json


def chart(root, by_id):
    if not {"04-autoscaling", "05-down"} <= by_id.keys():
        return False
    load, a = by_id["04-autoscaling"]
    down, b = by_id["05-down"]
    if "down_s" not in b["values"]:
        return False
    dt = lambda s: datetime.fromisoformat(s).timestamp()
    start, stopped, end = dt(a["start"]), dt(a["end"]), dt(b["end"])
    if not 0 <= dt(b["start"]) - stopped < 15:
        return False
    samples = []
    for folder in (load, down):
        for row in csv.DictReader((folder / "resources.csv").open()):
            samples.append(
                dict(
                    seconds=round(dt(row["timestamp"]) - start, 2),
                    ready=int(row["ready"]),
                    cpu=float(row["cpu_m"]) if row["cpu_m"] else None,
                )
            )
    # The successful terminal condition can fall between periodic samples.
    samples.append(dict(seconds=round(end - start, 2), ready=2, cpu=None))
    with (root / "scaling.csv").open("w") as f:
        w = csv.DictWriter(f, fieldnames=["seconds", "ready", "cpu"])
        w.writeheader()
        w.writerows(samples)
    x = lambda t: 82 + 710 * t / (end - start)
    cut = x(stopped - start)
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 840 440" font-family="system-ui,sans-serif" font-size="13" fill="#203532"><rect width="840" height="440" fill="white"/>',
        '<text x="22" y="27" font-size="18" font-weight="bold">Backend capacity during load and cooldown</text>',
        f'<rect x="82" y="61" width="{cut - 82:.1f}" height="321" fill="#eef5f3"/><text x="85" y="52">k6 running</text>',
        f'<path d="M{cut:.1f} 61V382" stroke="#859893" stroke-dasharray="4 4"/><text x="{cut + 7:.1f}" y="52">Load stopped</text>',
    ]
    for key, y0, high, label, color in [
        ("ready", 195, 5, "Ready pods", "#105847"),
        (
            "cpu",
            382,
            max(r["cpu"] or 0 for r in samples) or 1,
            "CPU in millicores",
            "#305b99",
        ),
    ]:
        svg.append(f'<text x="88" y="{y0 - 115}" font-weight="bold">{label}</text>')
        marks = range(6) if key == "ready" else [0, high / 2, high]
        for n in marks:
            y = y0 - 100 * n / high
            svg.append(
                f'<path d="M82 {y}H792" stroke="#d7e1df"/><text x="71" y="{y + 4}" text-anchor="end">{n:g}</text>'
            )
        points = [
            (x(r["seconds"]), y0 - r[key] * 100 / high)
            for r in samples
            if r[key] != None
        ]
        for i, (cx, cy) in enumerate(points):
            if i:
                px, py = points[i - 1]
                line = f"H{cx}V{cy}" if key == "ready" else f"L{cx} {cy}"
                svg.append(
                    f'<path d="M{px} {py}{line}" stroke="{color}" stroke-width="2" fill="none"/>'
                )
            svg.append(f'<circle cx="{cx}" cy="{cy}" r="2.2" fill="{color}"/>')
    for t in range(0, int(end - start) + 1, 30):
        svg.append(f'<text x="{x(t)}" y="404" text-anchor="middle">{t}s</text>')
    svg.append(
        '<text x="82" y="429">Dots show observations. CPU samples can lag changes in traffic and omit new pods.</text></svg>'
    )
    (root / "scaling.svg").write_text("".join(svg))
    return True
