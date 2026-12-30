"""Local end-to-end checks for the sprint. Run with python -m scripts.review."""

import argparse
import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from iot_platform.evidence import REPO, VERSION

from .browser import click, verify


def export(f):
    with f.page.expect_download() as dl:
        click(f, "Export run JSON")
    return json.loads(Path(dl.value.path()).read_text())


def choose(f, index, label):
    field = f.get_by_role("combobox").nth(index)
    field.click()
    if label.startswith("P-"):
        field.fill(label)
    f.get_by_role("option", name=label, exact=True).last.click(timeout=7000)
    f.wait_for_timeout(900)


def ask(f, q, expected):
    field = f.get_by_role("textbox", name="Equipment question")
    field.fill(q)
    field.press("Enter")
    verify(f, expected)


def amount(f, label, amount):
    field = f.get_by_role("spinbutton", name=label, exact=True)
    field.fill(str(amount))
    field.press("Enter")
    f.wait_for_timeout(550)


def screenshot(f, path):
    f.locator('[data-testid="stMain"]').evaluate("el=>el.scrollTop=0")
    f.wait_for_timeout(700)
    f.page.screenshot(path=str(path))


def review(url, shots):
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)

        def open_tab(query="", phone=False):
            w, h = (390, 844) if phone else (1366, 768)
            tab = browser.new_page(viewport=dict(width=w, height=h), is_mobile=phone)
            tab.goto(url + query)
            frame = tab.main_frame
            verify(frame, "Why this result?" if query else "Start 60-second tour")
            return frame

        a = open_tab("?device=P-017")
        b = open_tab("?device=P-012", True)
        click(b, "Ask")
        verify(b, "Knowledge assistant · P-012")
        click(b, "What is the latest bearing temperature?")
        other = export(b)
        assert other["request"]["device"] == "P-012"
        for d, preset, score, reading, receipt in [
            ("P-017", "Why is P-017 flagged?", 93.6, "71.88", "EV-6b170e0eaedb6b7d"),
            ("P-004", "Why is P-004 being monitored?", 44.5, "64.82", "EV-fdc11587b1fbf9bb"),
            ("P-023", "Why was P-023 withheld?", None, "60.94", "EV-ed198598326be497"),
            ("P-017", "Why is P-017 flagged?", 93.6, "71.88", "EV-6b170e0eaedb6b7d"),
        ]:
            if a.get_by_text("Equipment question", exact=True).count():
                click(a, "Device investigation")
                verify(a, "Why this result?")
                choose(a, 0, d)
            click(a, "Knowledge assistant")
            verify(a, "Knowledge assistant · " + d)
            # Streamlit sends the heading before subsequent widgets arrive.
            # Wait for the named field, then verify the fully rendered decision.
            field = a.get_by_role("textbox", name="Equipment question")
            expect(field).to_have_value(preset, timeout=10000)
            verify(a, str(score) + "/100" if score else "75 min old")
            assert field.input_value() == preset
            print("Verified preset", d, preset)
            click(a, preset)
            verify(a, str(score) + "/100" if score else "75 min old")
            if shots and d == "P-004":
                screenshot(a, shots / "after-context.png")
            ask(a, "What is the current bearing temperature?", reading + " °C")
            verify(a, receipt)
            if d == "P-017":
                ask(
                    a,
                    "What is the latest bearing temperature for P-017 at 12:00 UTC?",
                    reading + " °C",
                )
                a.wait_for_timeout(750)
                if shots:
                    screenshot(a, shots / "after-reading.png")
                    screenshot(a, "docs/assistant.png")
            if d == "P-004":
                verify(a, "median 64.50 °C")
            click(a, "View source reading")
            for item in ("Bronze ·", "Silver ·", "Gold ·"):
                verify(a, item)
            obj = export(a)
            assert obj["request"]["device"] == d and obj["decision"]["priority"] == score
            assert any(
                x["event_id"] == receipt and x["device"] == d and str(x["temp"]) == reading
                for x in obj["records"]
            )
        assert export(b)["request"] == other["request"]
        print(
            "Two deep links, four pump transitions, scoped questions, Bronze/Silver/Gold and downloads passed"
        )

        ask(a, "What is P-004's temperature?", "Switch to P-004")
        click(a, "Switch to P-004")
        verify(a, "44.5/100")
        ask(a, "Which pump needs review first?", "Review P-017 first")
        click(a, "Investigate P-017")
        click(a, "+15 min")
        verify(a, "95.1")
        click(a, "Reset replay")
        verify(a, "93.6")
        verify(a, "Review P-017 first")
        choose(a, 0, "Cedar Basin")
        verify(a, "No visible pump reaches")
        choose(a, 1, "Review")
        verify(a, "No pumps match")
        click(a, "Knowledge assistant")
        ask(a, "Which pump needs review first?", "No eligible pump")
        click(a, "Fleet overview")
        choose(a, 0, "Alder Quay")
        verify(a, "1 pump")
        choose(a, 1, "Assessment withheld")
        verify(a, "All visible assessments are withheld")
        click(a, "Reset replay")
        verify(a, "Review P-017 first")
        print("Named switch, fleet link, 93.6 → 95.1 → 93.6 and filters passed")
        for control, mode, marker in [
            ("No peers", "no_peers", "No peers test"),
            ("Tool timeout", "outage", "Tool outage test"),
            ("Test stale sensor", "stale", "Stale sensor test"),
            ("Disable model", "offline", "Model disabled"),
            ("Test invalid AI evidence", "invalid", "UNKNOWN-TEST rejected"),
            ("Reset", "normal", "93.6/100"),
        ]:
            click(a, "Reliability lab")
            verify(a, "Held-out replay")
            click(a, control)
            verify(a, marker)
            click(a, "Knowledge assistant")
            verify(a, "Knowledge assistant · P-017")
            verify(a, marker)
            obj = export(a)
            req = obj["request"]
            print("Downloaded", req["device"], req["scenario"], obj["decision"]["priority"])
            assert req["device"] == "P-017" and req["scenario"] == mode, (mode, req)
            if mode in ("outage", "stale"):
                assert obj["decision"]["priority"] is None
                verify(a, "Assessment withheld")
            else:
                assert obj["decision"]["coverage"] == (75 if mode == "no_peers" else 100)
                if mode != "no_peers":
                    assert obj["decision"]["priority"] == 93.6
                verify(a, str(obj["decision"]["priority"]) + "/100")
            assert obj["trace"][-1]["step"] == "Explanation"
            click(a, "Agent workflow")
            verify(a, req["run_id"])
            if mode != "normal":
                verify(a, marker)
        print("Fault controls, answer, timeline and exported run identity passed")

        click(a, "Business impact")
        verify(a, "166.67%")
        verify(a, "9.375%")
        verify(a, "$13,500.00")
        verify(a, "−$900.00")
        if shots:
            screenshot(a, "docs/impact.png")
        amount(a, "Hours at risk", 0)
        verify(a, "−$1,500.00")
        verify(a, "Break-even is undefined")
        click(a, "Reset to example")
        amount(a, "Intervention cost ($)", 0)
        amount(a, "Platform cost ($)", 0)
        verify(a, "undefined")
        click(a, "Reset to example")
        amount(a, "Cost per hour ($)", 100)
        verify(a, "unreachable")
        click(a, "Reset to example")
        verify(a, "$2,500.00")
        print(
            "Monthly assumptions, net loss, undefined ratios, unreachable, paired costs and reset passed"
        )

        f = open_tab()
        verify(f, "Investigate P-017")
        assert f.get_by_text("Investigate P-017", exact=True).first.bounding_box()["y"] < 720
        f.locator(".scatterlayer .point").first.wait_for()
        assert f.locator(".scatterlayer .point").first.bounding_box()["y"] < 768
        click(f, "Start 60-second tour")
        click(f, "Featured investigation")
        click(f, "Why this result?")
        verify(f, "Priority calculation")
        click(f, "Test stale sensor")
        verify(f, "60 min old")
        click(f, "Test invalid AI evidence")
        verify(f, "UNKNOWN-TEST rejected")
        click(f, "Reset")
        click(f, "End tour")
        click(f, "Ask")
        ask(f, "How hot is it right now?", "71.88 °C")
        click(f, "Reliability lab")
        verify(f, "12 of 37")
        verify(f, "6 of 18")
        click(f, "Architecture & Evidence")
        verify(f, "Implementation matrix")
        urls = f.locator("a[href]").evaluate_all("items=>items.map(i=>i.href)")
        pinned = [u for u in urls if u.startswith(REPO + "/blob/") or u.startswith(REPO + "/tree/")]
        assert len(pinned) >= 22 and all("/" + VERSION + "/" in u for u in pinned)
        assert REPO + "/actions" in urls
        b.page.goto(url)
        verify(b, "Investigate P-017")
        box = b.get_by_text("Investigate P-017", exact=True).first.bounding_box()
        assert box["y"] + box["height"] < 844
        for frame in (a, b, f):
            assert frame.evaluate("document.documentElement.scrollWidth<=innerWidth")
            assert not frame.locator('[data-testid="stException"]').count()
        print("Fresh tour, pinned paths, laptop chart, phone action and navigation passed")
        browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8543/")
    parser.add_argument("--screenshots", type=Path)
    opts = parser.parse_args()
    if opts.screenshots:
        opts.screenshots.mkdir(parents=True, exist_ok=True)
    review(opts.url, opts.screenshots)
