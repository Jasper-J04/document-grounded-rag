import argparse
import shutil
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def check(base_url: str, screenshots: Path):
    screenshots.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as tool:
        browser = tool.chromium.launch(executable_path=shutil.which("chromium"))
        desktop = browser.new_page(viewport={"width": 1440, "height": 950})
        errors = []
        desktop.on("pageerror", lambda error: errors.append(str(error)))
        desktop.goto(base_url, wait_until="networkidle")
        expect(desktop.locator("#service-status")).to_contain_text("Local CPU ready")
        desktop.get_by_role("button", name="Which matching URL pattern wins?").click()
        desktop.locator("#top-k").select_option("3")
        desktop.get_by_role("button", name="Ask with evidence").click()
        desktop.get_by_role("tab", name="Debug").click()
        expect(desktop.get_by_text("Generating a cited draft", exact=True)).to_be_visible()
        expect(desktop.locator("#trace-state")).to_have_text("Running")
        expect(desktop.locator("#trace-state")).to_have_text("Complete", timeout=180_000)
        desktop.get_by_text("Draft received", exact=True).click()
        expect(desktop.locator("#payload")).to_contain_text('"completion_tokens"')
        assert "Authorization" not in desktop.locator("#payload").text_content()
        desktop.get_by_text("Claim checks complete", exact=True).click()
        expect(desktop.locator("#payload")).to_contain_text("verdicts")
        desktop.screenshot(path=str(screenshots / "debug.png"), full_page=True)
        desktop.get_by_role("tab", name="Ask", exact=True).click()
        expect(desktop.locator("#answer-content")).to_contain_text("path_info")
        desktop.get_by_role("button", name="Show evidence S1", exact=True).first.click()
        expect(desktop.locator("#evidence-S1")).to_have_attribute("open", "")
        source = desktop.locator("#evidence-S1 .source-link").get_attribute("href")
        assert source.startswith("https://github.com/django/django/blob/") and "#L" in source
        desktop.screenshot(path=str(screenshots / "ask.png"), full_page=True)
        desktop.locator("#question").fill("zzqvqxspork zznoframework zznonexistentfact")
        desktop.get_by_role("button", name="Ask with evidence").click()
        expect(desktop.locator("#answer-state")).to_contain_text("Insufficient evidence")
        expect(desktop.locator("#source-count")).to_have_text("0 passages")
        mobile = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        mobile.goto(base_url, wait_until="networkidle")
        expect(mobile.locator("#question")).to_be_visible()
        assert mobile.evaluate("document.documentElement.scrollWidth === innerWidth")
        mobile.screenshot(path=str(screenshots / "mobile.png"), full_page=True)
        assert not errors, errors
        browser.close()
    print("Browser acceptance passed for live Debug, grounded answer, evidence links, abstention, and mobile layout.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Verify the live app in Chromium.")
    parser.add_argument("--url", default="http://127.0.0.1:3000")
    parser.add_argument("--screenshots", type=Path, default=Path(".rag/screenshots"))
    args = parser.parse_args()
    check(args.url, args.screenshots)
