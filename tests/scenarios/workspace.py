"""Run the supervisor's registration, CSV, attachment and report flow in Chrome."""

from evidence import *
from playwright.sync_api import sync_playwright


def workspace():
    with (
        Experiment(
            "web-workflow",
            "Verify the web forms",
            "Can an owner manage a fresh workspace without administrator help?",
            "Register a generated account. Import mixed rows, upload and download a sample, delete it and export the report.",
            "Empty workspace, one accepted row, three row errors, identical file bytes and one meeting in the report.",
        ) as e,
        sync_playwright() as pw,
    ):
        chrome = (
            pw.chromium.launch(channel="chrome", headless=True)
            if sys.platform == "darwin"
            else pw.chromium.launch(headless=True)
        )
        p = chrome.new_page(viewport={"width": 1280, "height": 850})
        p.set_default_timeout(10000)
        p.goto(URL + "/register/")
        ident = secrets.token_hex(4)
        p.get_by_label("Organization", exact=True).fill("Panel Demo " + ident)
        p.get_by_label("Owner name").fill("Lab owner")
        p.get_by_label("Email").fill(ident + "@lab.test")
        p.get_by_label("Password").fill(secret()["demo"])
        p.get_by_role("button", name="Create workspace").click()
        p.get_by_text("No matching meetings.").wait_for()
        e.val["provisioning"] = p.get_by_role("status").inner_text()
        p.screenshot(path=e.dir / "new-workspace.png")

        def click(label):
            p.get_by_role("button", name=label, exact=True).click()

        click("CSV import")
        p.locator("input[type=file]").set_input_files("sample-data/mixed.csv")
        click("Import CSV")
        p.get_by_text("1 accepted · 3 rejected").first.wait_for()
        p.get_by_text("Row 3 · Duplicate title and start").wait_for()
        p.screenshot(path=e.dir / "import.png")
        click("Files")
        p.locator("input[type=file]").set_input_files("sample-data/valid.csv")
        click("Upload")
        with p.expect_download() as download:
            click("valid.csv")
        assert (
            download.value.path().read_bytes()
            == Path("sample-data/valid.csv").read_bytes()
        )
        e.val["bytes"] = len(download.value.path().read_bytes())
        p.once("dialog", lambda d: d.accept())
        click("Delete")
        p.get_by_text("0 B used", exact=False).wait_for()
        click("Reports")
        with p.expect_download() as report:
            click("Export CSV")
        assert "total,1" in report.value.path().read_text()
        p.screenshot(path=e.dir / "reports.png")
        chrome.close()
        e.finish(
            "All workspace steps completed and downloaded contents matched.",
            "A single-owner synthetic flow exercises the entire ingress and storage path.",
        )


if __name__ == "__main__":
    workspace()
