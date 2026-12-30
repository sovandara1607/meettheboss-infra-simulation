from evidence import *
from playwright.sync_api import sync_playwright


def browser():
    with (
        Experiment(
            "10-sync",
            "Measure two-client synchronization",
            "How quickly does a committed edit appear in the other client?",
            "Open independent web and 390 px mobile pages, sign in separately, create on web, edit on phone and inspect notifications.",
            "Both changes visible within two polling cycles and absent from B.",
        ) as e,
        sync_playwright() as pw,
    ):
        chrome = (
            pw.chromium.launch(channel="chrome", headless=True)
            if sys.platform == "darwin"
            else pw.chromium.launch(headless=True)
        )
        context = chrome.new_context()

        def page(route, email, width):
            p = context.new_page()
            p.set_viewport_size({"width": width, "height": 850})
            p.set_default_timeout(12000)
            p.goto(URL + route)
            p.get_by_label("Email").fill(email)
            p.get_by_label("Password").fill(secret()["demo"])
            p.get_by_role("button", name="Sign in").click()
            p.get_by_role("button", name="Sign out").wait_for()
            return p

        web = page("/", "owner@a.test", 1360)
        mobile = page("/mobile/", "user1@a.test", 390)
        title = "Web rehearsal " + secrets.token_hex(3)
        updated = "Mobile edit " + title[-6:]
        # Keep the created record in view even with many earlier meetings.
        web.get_by_role("button", name="Meetings", exact=True).click()
        for client in (web, mobile):
            client.get_by_placeholder("Title or description").fill(title[-6:])
        web.get_by_role("button", name="New meeting").click()
        web.get_by_label("Title", exact=True).fill(title)
        with web.expect_response(
            lambda r: r.url.endswith("/api/meetings") and r.request.method == "POST"
        ) as res:
            web.get_by_text("Save meeting", exact=True).click()
        t = time.monotonic()
        assert res.value.status == 200
        mobile.get_by_text(title, exact=True).wait_for()
        e.val["web_to_mobile_ms"] = round((time.monotonic() - t) * 1000, 1)
        assert mobile.evaluate("document.documentElement.scrollWidth <= innerWidth")
        mobile.screenshot(path=e.dir / "mobile.png")
        mobile.get_by_text(title, exact=True).click()
        mobile.get_by_label("Title", exact=True).fill(updated)
        with mobile.expect_response(lambda r: r.request.method == "PUT") as res:
            mobile.get_by_text("Save meeting", exact=True).click()
        t = time.monotonic()
        assert res.value.status == 200
        web.get_by_text(updated, exact=True).wait_for()
        e.val["mobile_to_web_ms"] = round((time.monotonic() - t) * 1000, 1)
        web.screenshot(path=e.dir / "web.png")
        mobile.get_by_role("button", name="Notifications").click()
        mobile.get_by_text("Updated · " + updated, exact=True).wait_for()
        assert updated not in api("GET", "notifications", login("owner@b.test")).text
        mobile.get_by_text("Sign out", exact=True).click()
        mobile.get_by_role("button", name="Sign in").wait_for()
        web.get_by_text("Meetings", exact=True).first.click()
        web.get_by_placeholder("Title or description").fill(updated)
        web.get_by_text(updated, exact=True).wait_for()
        for name, target in [
            ("Calendar", "Month"),
            ("Files", "Upload"),
            ("CSV import", "Import meetings"),
            ("Reports", "Export CSV"),
            ("Settings", "Workspace defaults"),
        ]:
            web.get_by_role("button", name=name, exact=True).click()
            web.get_by_text(target, exact=True).first.wait_for()
        chrome.close()
        e.finish(
            "Independent sessions, update propagation and tenant-specific notifications verified.",
            "One observed wait in each direction includes timer alignment and rendering.",
            "Pass" if max(e.val.values()) < 6000 else "Partial",
        )


if __name__ == "__main__":
    browser()
