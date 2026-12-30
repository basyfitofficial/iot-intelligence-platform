"""Run against the Streamlit process in a separate terminal. Requires Chrome."""

import argparse
import json
from pathlib import Path

from playwright.sync_api import sync_playwright


def click(page, text):
    page.get_by_text(text, exact=True).filter(visible=True).first.click(timeout=10000)
    page.wait_for_timeout(1400 if ".streamlit.app" in page.url else 750)
    assert not page.locator('[data-testid="stException"]').count(), page.locator(
        "body"
    ).inner_text()[-900:]


def verify(page, text):
    page.get_by_text(text, exact=False).filter(visible=True).first.wait_for(
        state="visible", timeout=25000
    )


def open_app(tab, url):
    """Community Cloud wraps the application in a frame. Local Streamlit does not."""
    tab.goto(url, wait_until="domcontentloaded", timeout=90000)
    for _ in range(120):
        for frame in tab.frames:
            if frame.get_by_text("Investigate P-017", exact=True).count():
                return frame
        tab.wait_for_timeout(750)
    raise RuntimeError("The public fleet did not render within 90 seconds")


def smoke(url, shot):
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        a = browser.new_page(viewport={"width": 1440, "height": 1000})
        b = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True)
        a, b = open_app(a, url), open_app(b, url)
        for page in (a, b):
            verify(page, "Investigate P-017")
            assert not page.locator('[data-testid="stException"]').count()
            page.locator(".scatterlayer .point").first.wait_for()
            page.wait_for_timeout(800)
            assert "93.6" in page.locator("body").inner_text()
            assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth")
        if shot:
            a.page.screenshot(path="docs/fleet.png")
            b.page.screenshot(path="docs/mobile.png")
        print("Fleet rendered at 1440 and 390 px")
        click(a, "Investigate P-017")
        verify(a, "Counterevidence")
        point = a.locator(".scatterlayer .point").nth(12)
        point.scroll_into_view_if_needed()
        box = point.bounding_box()
        a.page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        verify(a, "event_id")
        print("Chart receipt selection passed")
        click(a, "Why this result?")
        verify(a, "GUIDE.r2#drift")
        verify(a, "Priority calculation")
        verify(a, "Recorded LLM output")
        with a.page.expect_download() as dl:
            click(a, "Export run JSON")
        result = json.loads(Path(dl.value.path()).read_text())
        assert result["decision"]["priority"] == 93.6
        click(a, "Test stale sensor")
        verify(a, "Assessment withheld")
        assert "93.6" not in a.locator("body").inner_text()
        assert "93.6" in b.locator("body").inner_text()
        click(a, "Test invalid AI evidence")
        verify(a, "UNKNOWN-TEST rejected")
        click(a, "Why this result?")
        verify(a, "Deterministic fallback")
        click(a, "Reset")
        verify(a, "93.6")
        print("JSON export, withheld state, invalid ID and reset passed")
        click(b, "Investigate P-017")
        click(b, "Test stale sensor")
        verify(b, "Assessment withheld")
        click(b, "Reset")
        verify(b, "93.6")
        print("Independent mobile session passed")
        for view, marker in [
            ("Agent workflow", "Run timeline"),
            ("Knowledge assistant", "Equipment question"),
            ("Reliability lab", "Held-out replay"),
            ("Business impact", "$2,500"),
            ("Architecture & Evidence", "Implementation matrix"),
            ("About the creator", "independent portfolio"),
        ]:
            click(a, view)
            verify(a, marker)
            if view == "Architecture & Evidence":
                assert a.locator('img[alt*="Python directly"]').evaluate("el=>el.naturalWidth>0")
                assert "github.com/basyfitofficial/iot-intelligence-platform" in a.get_by_text(
                    "Source repository"
                ).get_attribute("href")
                click(a, "FastAPI · in-process ASGI demonstration")
                with a.page.expect_download() as dl:
                    click(a, "Download OpenAPI")
                assert "/v1/assessments" in json.loads(Path(dl.value.path()).read_text())["paths"]
            if view == "Knowledge assistant":
                click(a, "When will the pump fail?")
                verify(a, "No supporting evidence")
            print(view, "passed")
        click(a, "Fleet overview")
        click(a, "+15 min")
        verify(a, "12:15 UTC")
        click(a, "Reset replay")
        verify(a, "12:00 UTC")
        browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("url", nargs="?", default="http://127.0.0.1:8543")
    parser.add_argument("--screenshots", action="store_true")
    args = parser.parse_args()
    smoke(args.url, args.screenshots)
