from evidence import *
from monitor import graf
from playwright.sync_api import sync_playwright


def check():
    with Experiment(
        "monitoring",
        "Verify live infrastructure metrics",
        "Can students connect routing and scaling to measurements?",
        "Read admin diagnostics, verify RBAC and all four dashboard UIDs, then render the page.",
        "Real CPU, request metrics, Grafana data source and no observer writes.",
    ) as e:
        a = login("admin@lab.test")

        def data():
            x = api("GET", "infra", a).json()
            if x.get("state", {}).get("rps"):
                return x

        x = retry(data, 12, 3)
        write(e.dir / "state.json", x)
        s = x["state"]
        e.val.update(
            {
                k: s.get(k)
                for k in [
                    "rps",
                    "avg",
                    "p95",
                    "errors",
                    "current",
                    "desired",
                    "utilization",
                    "target",
                ]
            }
        )
        assert (
            all(v is not None for v in e.val.values())
            and len(s["nodes"]) == 3
            and s["pods"][0]["cpu"] is not None
        )
        e.val["grafana"] = [
            graf("dashboards/uid/mtb-" + str(n))["dashboard"]["title"]
            for n in range(1, 5)
        ]
        assert graf("datasources/uid/mtb/health")["status"] == "OK"
        for verb, res in [("delete", "pods"), ("get", "secrets")]:
            assert (
                k(
                    "auth",
                    "can-i",
                    verb,
                    res,
                    "--as=system:serviceaccount:mtb-monitoring:observer",
                    check=False,
                )
                == "no"
            )
        with sync_playwright() as pw:
            chrome = (
                pw.chromium.launch(channel="chrome", headless=True)
                if sys.platform == "darwin"
                else pw.chromium.launch(headless=True)
            )
            p = chrome.new_page(viewport={"width": 1380, "height": 950})
            p.goto(URL + "/infra/")
            p.get_by_label("Email").fill("admin@lab.test")
            p.get_by_label("Password").fill(secret()["demo"])
            p.get_by_role("button", name="Sign in").click()
            p.get_by_text("Local simulation · meettheboss-lab").wait_for(timeout=15000)
            p.locator(".hit").first.wait_for()
            p.screenshot(path=e.dir / "infrastructure.png", full_page=True)
            chrome.close()
        e.finish(
            "Live data, restricted observer, Grafana and highlighted replica verified.",
            "Histogram quantiles estimate latency over scrape windows. k6 measures client-side timing.",
        )


if __name__ == "__main__":
    check()
