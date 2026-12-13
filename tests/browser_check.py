import argparse
import json
import shutil
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


ARCHIVE = Path(__file__).resolve().parents[1] / "output/2026-11-26-cloud-rerun/data/http"
RECORDINGS = ("ask-routing", "ask-no-evidence", "compare-checking", "compare-method", "compare-top-k")


def replay_streams(page, names=RECORDINGS):
    """Use the archived SSE frames, keeping evidence and experiment endpoints live."""
    requests = []
    for name in names:
        requests.extend(json.loads((ARCHIVE / f"{name}.json").read_text(encoding="utf-8")))

    def respond(route):
        if not requests:
            route.abort()
            return
        record = requests.pop(0)
        assert route.request.post_data_json == record["request"]
        assert route.request.url.split("/api/")[1] == record["url"].split("/api/")[1]
        body = "".join(f"data: {json.dumps(event)}\n\n" for event in record["events"])
        route.fulfill(content_type="text/event-stream", body=body)

    def methods(route):
        status = route.fetch().json()
        route.fulfill(json={**status, "methods": ["bm25", "dense", "rrf"]})

    page.route("**/api/status", methods)
    page.route("**/api/ask*", respond)
    return requests


def check_comparisons(page, screenshots, replay):
    page.locator("#compare-tab").click()
    factors = ("checking", "method", "top_k") if replay else ("checking",)
    for factor in factors:
        page.locator("#compare-factor").select_option(factor)
        page.locator("#compare-example").click()
        page.locator("#compare-submit").click()
        expect(page.locator("#compare-state")).to_have_text("Complete", timeout=5000 if replay else 360_000)
        if factor == "checking":
            diff = page.locator("#compare-diff")
            expect(diff).to_contain_text("Run A")
            diff.locator("summary").click()
            expect(page.locator('#compare-run-a [data-stage="verification"]')).to_have_attribute("data-status", "skipped")
            expect(page.locator('#compare-run-b [data-stage="verification"]')).to_have_attribute("data-status", "complete")
            page.screenshot(path=str(screenshots / "compare-diff.png"), full_page=True)
            if not replay:
                return
            expect(diff).to_contain_text("Run A 3 → Run B 2 · 1 newly flagged")
            conflict = diff.locator('[data-status="conflicting"]')
            expect(conflict.locator(".diff-reason")).not_to_be_empty()
            conflict.locator(".citation").first.click()
            expect(page.locator("#run-B-evidence-S3")).to_have_attribute("open", "")
            page.locator("#run-B-evidence-S3 .inspect-evidence").click()
            expect(page.locator("#retrieved-passage")).to_be_visible()
            page.keyboard.press("Escape")
        else:
            expect(page.locator("#compare-diff")).to_be_empty()
            expect(page.locator('.compare-run [data-stage="verification"][data-status="skipped"]')).to_have_count(2)
            expect(page.locator('#compare-run-b [data-stage="embedding"]')).to_have_attribute("data-status", "complete")
            expect(page.locator("#compare-run-b .answer-diff")).to_contain_text("Checking off")

    # This archived draft already had one uncited claim before semantic checking.
    with (ARCHIVE.parent / "runs/formal/paired.jsonl").open(encoding="utf-8") as records:
        pair = next(row for row in map(json.loads, records)
                    if row["question_id"] == "django-18" and row["method"] == "bm25" and row["top_k"] == 3)
    summary = page.evaluate("""({draft, checked, unchecked, evidence}) => {
        const target = document.createElement("div");
        renderAnswerDiff(target, draft, {...checked, evidence}, "test-", unchecked);
        return target.querySelector("summary").textContent;
    }""", pair)
    assert "Run A 1 → Run B 0 · 1 newly flagged · 1 already flagged" in summary, summary


def check_experiments(page, screenshots):
    page.locator("#experiments-tab").click()
    batch = page.locator("#experiment-batch")
    batch.select_option("2026-11-26-cloud-rerun")
    expect(page.locator(".experiment-bar")).to_have_count(17)
    paired = page.locator(".experiment-chart").last.locator(".experiment-value").first
    expect(paired).to_have_text("95.17 s")
    bar = page.locator(".experiment-chart").last.locator(".experiment-track span").first
    width = bar.bounding_box()["width"]
    page.screenshot(path=str(screenshots / "experiments.png"), full_page=True)
    batch.select_option("2026-11-24-initial-evaluation")
    expect(paired).to_have_text("47.97 s")
    assert abs(bar.bounding_box()["width"] / width - 47.97 / 95.17) < 0.01
    page.locator("#retrieval-metric").select_option("median_ms")
    expect(page.locator(".experiment-value").first).to_have_text("2.06 ms")
    page.locator("#checking-metric").select_option("shown_claims")
    expect(paired).to_have_text("109")
    page.locator("#experiment-study").select_option("pilot")
    expect(page.locator(".experiment-stats")).to_contain_text("11 questions")
    page.locator("#experiment-scope").select_option("flask")
    expect(page.locator(".experiment-stats")).to_contain_text("5 questions")


def check(base_url: str, screenshots: Path, replay: bool = False):
    screenshots.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as tool:
        browser = tool.chromium.launch(executable_path=shutil.which("chromium"))
        desktop = browser.new_page(viewport={"width": 1440, "height": 950})
        errors = []
        desktop.on("pageerror", lambda error: errors.append(str(error)))
        if replay:
            remaining = replay_streams(desktop)
        desktop.goto(base_url, wait_until="networkidle")
        if not replay:
            expect(desktop.locator("#service-status")).to_contain_text("Local CPU ready")
        desktop.get_by_role("button", name="Which matching URL pattern wins?").click()
        desktop.locator("#top-k").select_option("3")
        desktop.get_by_role("button", name="Ask with evidence").click()
        desktop.get_by_role("tab", name="Debug").click()
        expect(desktop.get_by_text("Generating a cited draft", exact=True)).to_be_visible()
        if not replay:
            expect(desktop.locator("#trace-state")).to_have_text("Running")
            expect(desktop.locator('#debug-pipeline [data-stage="generation"]')).to_have_attribute("data-status", "started")
            desktop.screenshot(path=str(screenshots / "pipeline-running.png"), full_page=True)
        expect(desktop.locator("#trace-state")).to_have_text("Complete", timeout=360_000)
        desktop.get_by_text("Draft received", exact=True).click()
        expect(desktop.locator("#payload")).to_contain_text('"completion_tokens"')
        assert "Authorization" not in desktop.locator("#payload").text_content()
        desktop.get_by_text("Claim checks complete", exact=True).click()
        expect(desktop.locator("#payload")).to_contain_text("verdicts")
        desktop.screenshot(path=str(screenshots / "debug.png"), full_page=True)
        desktop.get_by_role("tab", name="Ask", exact=True).click()
        expect(desktop.locator("#answer-content")).to_contain_text("path_info")
        expect(desktop.locator('#ask-pipeline [data-status="complete"]')).to_have_count(3)
        desktop.locator('#ask-pipeline [data-stage="retrieval"] button').click()
        expect(desktop.locator("#payload")).to_contain_text("Retrieved 3 passages")
        desktop.locator("#ask-tab").click()
        desktop.locator("#answer-diff summary").click()
        expect(desktop.locator('#answer-diff [data-status="supported"]').first).to_be_visible()
        desktop.get_by_role("button", name="Show evidence S1", exact=True).first.click()
        expect(desktop.locator("#evidence-S1")).to_have_attribute("open", "")
        source = desktop.locator("#evidence-S1 .source-link").get_attribute("href")
        assert source.startswith("https://github.com/django/django/blob/") and "#L" in source
        desktop.screenshot(path=str(screenshots / "ask.png"), full_page=True)
        desktop.locator("#evidence-S1 .inspect-evidence").click()
        included = desktop.locator('#retrieved-passage [data-included="true"]')
        expect(included).to_have_count(13)
        assert included.all_text_contents() == desktop.locator("#model-excerpt .inspector-line").all_text_contents()
        expect(desktop.locator('#retrieved-passage [data-included="false"]')).to_have_count(11)
        desktop.screenshot(path=str(screenshots / "inspector.png"))
        desktop.keyboard.press("Escape")
        expect(desktop.locator("#evidence-S1 .inspect-evidence")).to_be_focused()
        desktop.locator("#question").fill("zzqvqxspork zznoframework zznonexistentfact")
        desktop.get_by_role("button", name="Ask with evidence").click()
        expect(desktop.locator("#answer-state")).to_contain_text("Insufficient evidence")
        expect(desktop.locator("#source-count")).to_have_text("0 passages")
        expect(desktop.locator('#ask-pipeline [data-status="skipped"]')).to_have_count(3)
        expect(desktop.locator("#answer-diff")).to_contain_text("No claims to check")
        check_comparisons(desktop, screenshots, replay)
        if replay:
            assert not remaining
            # A network failure must clear the previous result and end the pipeline.
            desktop.locator("#ask-tab").click()
            desktop.locator("#submit").click()
            expect(desktop.locator("#answer-diff")).to_be_empty()
            expect(desktop.locator("#ask-pipeline .pipeline-status")).to_have_text("Failed")
        check_experiments(desktop, screenshots)
        mobile = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        mobile.on("pageerror", lambda error: errors.append(str(error)))
        if replay:
            replay_streams(mobile, ("ask-routing",))
        mobile.goto(base_url, wait_until="networkidle")
        expect(mobile.locator("#question")).to_be_visible()
        assert mobile.evaluate("document.documentElement.scrollWidth === innerWidth")
        mobile.screenshot(path=str(screenshots / "mobile.png"), full_page=True)
        if replay:
            mobile.get_by_role("button", name="Which matching URL pattern wins?").click()
            mobile.locator("#top-k").select_option("3")
            mobile.locator("#submit").click()
            mobile.locator("#answer-diff summary").click()
            assert mobile.evaluate("document.documentElement.scrollWidth === innerWidth")
            mobile.locator("#answer-diff .citation").first.click()
            mobile.locator("#evidence-S1 .inspect-evidence").click()
            expect(mobile.locator("#retrieved-passage")).to_be_visible()
            assert mobile.locator("#evidence-inspector").evaluate("dialog => dialog.scrollWidth <= dialog.clientWidth")
            mobile.screenshot(path=str(screenshots / "mobile-inspector.png"))
            mobile.get_by_role("button", name="Close").click()
        mobile.locator("#experiments-tab").click()
        expect(mobile.locator(".experiment-chart").first).to_be_visible()
        assert mobile.evaluate("document.documentElement.scrollWidth === innerWidth")
        mobile.screenshot(path=str(screenshots / "mobile-experiments.png"), full_page=True)
        assert not errors, errors
        browser.close()
    print("Browser acceptance passed with", "archived SSE replay." if replay else "live model responses.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Verify the live app in Chromium.")
    parser.add_argument("--url", default="http://127.0.0.1:3000")
    parser.add_argument("--screenshots", type=Path, default=Path(".rag/screenshots"))
    parser.add_argument("--replay", action="store_true", help="Replay archived Ask and Compare streams without model calls")
    args = parser.parse_args()
    check(args.url, args.screenshots, args.replay)
