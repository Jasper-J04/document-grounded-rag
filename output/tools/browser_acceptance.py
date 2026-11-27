"""Capture real Compare and local-chat requests through the Chromium UI."""

import json
import shutil

from playwright.sync_api import expect, sync_playwright


from scripts._experiment_paths import DATA as OUTPUT
BASE_URL = "http://127.0.0.1:3000"


def capture(name, responses):
    records = []
    for response in responses:
        raw = response.text()
        events = [json.loads(line[6:]) for line in raw.splitlines() if line.startswith("data: ")]
        assert response.status == 200 and events and events[-1]["type"] in ("result", "done"), events[-1:]
        assert not any(event["type"] == "error" for event in events)
        records.append({
            "url": response.url, "request": response.request.post_data_json,
            "status": response.status, "content_type": response.headers["content-type"],
            "browser_timing_ms": response.request.timing, "events": events,
            "heartbeat_count": raw.count(": keep-alive"),
        })
    (OUTPUT / "http" / f"{name}.json").write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n")
    responses.clear()
    return records


def ask(page, responses):
    page.goto(BASE_URL, wait_until="networkidle")
    expect(page.locator("#service-status")).to_contain_text("Local CPU ready")
    page.get_by_role("button", name="Which matching URL pattern wins?").click()
    page.locator("#top-k").select_option("3")
    page.get_by_role("button", name="Ask with evidence").click()
    page.locator("#debug-tab").click()
    expect(page.get_by_text("Generating a cited draft", exact=True)).to_be_visible()
    expect(page.locator("#trace-state")).to_have_text("Running")
    expect(page.locator("#trace-state")).to_have_text("Complete", timeout=360_000)
    capture("ask-routing", responses)
    page.get_by_text("Claim checks complete", exact=True).click()
    expect(page.locator("#payload")).to_contain_text("verdicts")
    page.screenshot(path=str(OUTPUT / "browser" / "debug.png"), full_page=True)
    page.locator("#ask-tab").click()
    expect(page.locator("#answer-content")).to_contain_text("path_info")
    page.get_by_role("button", name="Show evidence S1", exact=True).first.click()
    expect(page.locator("#evidence-S1")).to_have_attribute("open", "")
    source = page.locator("#evidence-S1 .source-link").get_attribute("href")
    assert source.startswith("https://github.com/django/django/blob/") and "#L" in source
    page.screenshot(path=str(OUTPUT / "browser" / "ask.png"), full_page=True)
    page.locator("#question").fill("zzqvqxspork zznoframework zznonexistentfact")
    page.get_by_role("button", name="Ask with evidence").click()
    expect(page.locator("#answer-state")).to_contain_text("Insufficient evidence")
    expect(page.locator("#source-count")).to_have_text("0 passages")
    capture("ask-no-evidence", responses)
    page.screenshot(path=str(OUTPUT / "browser" / "no-evidence.png"), full_page=True)
    print("Ask: real cited answer, live Debug, line link and no-evidence path verified.", flush=True)


def compare(page, responses):
    page.goto(BASE_URL, wait_until="networkidle")
    expect(page.locator("#service-status")).to_contain_text("Local CPU ready")
    page.locator("#compare-tab").click()
    for name, config, requests in (("method", "method", 2), ("top-k", "top_k", 2), ("checking", "checking", 1)):
        page.locator("#compare-factor").select_option(config)
        page.locator("#compare-example").click()
        page.get_by_role("button", name="Run comparison").click()
        expect(page.locator("#compare-state")).to_have_text("Complete", timeout=720_000)
        expect(page.locator(".compare-run-settings").first).to_contain_text("Top-k")
        expect(page.locator(".compare-run-settings").last).to_contain_text("Evidence check")
        assert len(responses) == requests, (name, len(responses))
        records = capture(f"compare-{name}", responses)
        if config == "checking":
            events = records[0]["events"]
            baseline, result = (event for event in events if event["type"] in ("baseline", "result"))
            assert baseline["request_id"] == result["request_id"]
            assert baseline["answer"]["evidence"] == result["answer"]["evidence"]
            assert baseline["settings"] == {**result["settings"], "verify": False}
            assert result["settings"]["verify"]
            assert sum(e.get("stage") == "generation" and e.get("status") == "complete" for e in events) == 1
        page.screenshot(path=str(OUTPUT / "browser" / f"compare-{name}.png"), full_page=True)
        print(f"Compare {name}: {requests} real request(s), both variants completed.", flush=True)


def chat(page, responses):
    page.goto(f"{BASE_URL}/chat", wait_until="networkidle")
    for message in (
        "For this chat, the project codename is LANTERN-73. Reply only with the word Recorded.",
        "What project codename did I ask you to remember? Reply with the codename only.",
    ):
        page.locator("#chat-message").fill(message)
        with page.expect_response(lambda response: response.url.endswith("/api/chat"), timeout=360_000):
            page.locator("#chat-send").click()
        expect(page.locator("#chat-send")).to_be_enabled(timeout=360_000)
    records = capture("local-chat", responses)
    assert len(records) == 2
    for turns, record in enumerate(records):
        assert record["events"][0]["history_turns"] == turns
    recalled = "".join(event["text"] for event in records[1]["events"] if event["type"] == "delta")
    assert "LANTERN-73" in recalled, recalled
    page.screenshot(path=str(OUTPUT / "browser" / "local-chat.png"), full_page=True)
    page.locator("#chat-clear").click()
    expect(page.locator("#chat-empty")).to_be_visible()
    print("Local chat: live stream, one prior turn, codename recalled and reset verified.", flush=True)


def main():
    for directory in ("browser", "http"):
        (OUTPUT / directory).mkdir(parents=True, exist_ok=True)
    responses, errors = [], []
    with sync_playwright() as tool:
        browser = tool.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(viewport={"width": 1440, "height": 950})

        def collect(response):
            if response.request.method == "POST" and response.url.startswith(f"{BASE_URL}/api/"):
                responses.append(response)

        page.on("response", collect)
        page.on("pageerror", lambda error: errors.append(str(error)))
        ask(page, responses)
        compare(page, responses)
        chat(page, responses)
        assert not errors, errors
        mobile = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        mobile.goto(BASE_URL, wait_until="networkidle")
        expect(mobile.locator("#question")).to_be_visible()
        assert mobile.evaluate("document.documentElement.scrollWidth === innerWidth")
        mobile.screenshot(path=str(OUTPUT / "browser" / "mobile.png"), full_page=True)
        print("Mobile: form visible and no horizontal overflow at 390 px.", flush=True)
        browser.close()


if __name__ == "__main__":
    main()
