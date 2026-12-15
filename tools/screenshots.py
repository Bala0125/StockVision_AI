"""Capture real screenshots of every tab with Playwright and check for UI errors.

Usage (app must be running):
    python tools/screenshots.py --url http://localhost:8501 --tickers AAPL TCS.NS
    python tools/screenshots.py --check-only        # smoke test: no files written

Exits with status 1 if Streamlit shows an exception on any tab.
Requires: pip install -r requirements-dev.txt && python -m playwright install chromium
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "deliverables" / "screenshots"
TABS = ["Analysis", "Model Performance", "Portfolio", "History", "About"]


def wait_idle(page: Page, timeout: int = 180_000) -> None:
    """Wait until Streamlit has finished running the script."""
    page.wait_for_timeout(1200)
    page.wait_for_function(
        "() => !document.querySelector('[data-testid=\"stStatusWidget\"]')"
        " || !document.querySelector('[data-testid=\"stStatusWidget\"]').innerText.includes('Running')",
        timeout=timeout,
    )
    page.wait_for_selector("[data-testid='stSpinner']", state="detached", timeout=timeout)
    page.wait_for_timeout(2500)  # let plotly finish drawing


def errors_on_page(page: Page) -> list[str]:
    return [e.inner_text()[:500] for e in page.query_selector_all("[data-testid='stException']")]


def full_screenshot(page: Page, path: Path) -> None:
    """Streamlit scrolls inside its main container, so grow the viewport to fit it first."""
    h = page.evaluate(
        "() => { const m = document.querySelector('[data-testid=\"stMain\"]') || document.body;"
        " return Math.max(m.scrollHeight, 1000); }"
    )
    page.set_viewport_size({"width": 1440, "height": min(int(h) + 40, 9000)})
    page.wait_for_timeout(1500)
    page.screenshot(path=str(path), full_page=True)
    page.set_viewport_size({"width": 1440, "height": 1000})
    page.wait_for_timeout(500)


def analyze(page: Page, ticker: str) -> None:
    box = page.get_by_role("textbox", name="Ticker symbol")
    box.fill(ticker)
    page.get_by_role("button", name="🔍 Analyze").click()
    wait_idle(page)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8501")
    ap.add_argument("--tickers", nargs="+", default=["AAPL", "TCS.NS"])
    ap.add_argument("--check-only", action="store_true")
    ap.add_argument("--invalid", default="INVALIDXYZ", help="also check an invalid ticker is handled")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    problems: list[str] = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 1000}, device_scale_factor=1)
        page.goto(args.url, wait_until="networkidle")
        wait_idle(page)
        for t in args.tickers:
            analyze(page, t)
            for tab in TABS:
                page.get_by_role("tab", name=tab).click()
                wait_idle(page)
                errs = errors_on_page(page)
                if errs:
                    problems.append(f"{t}/{tab}: {errs}")
                if not args.check_only:
                    name = f"{t.replace('.', '_')}_{TABS.index(tab) + 1}_{tab.lower().replace(' ', '_')}.png"
                    full_screenshot(page, OUT / name)
                    print("saved", name)
            page.get_by_role("tab", name="Analysis").click()
        if args.invalid:
            analyze(page, args.invalid)
            alerts = " ".join(a.inner_text() for a in page.query_selector_all("[data-testid='stAlert']"))
            if "No data found" not in alerts and "not a valid" not in alerts and "Could not reach" not in alerts:
                problems.append(f"invalid ticker message missing (alerts: {alerts[:200]})")
            if errors_on_page(page):
                problems.append("exception shown for invalid ticker")
            if not args.check_only:
                page.screenshot(path=str(OUT / "invalid_ticker_message.png"), full_page=False)
                print("saved invalid_ticker_message.png")
        browser.close()
    if problems:
        print("PROBLEMS:\n" + "\n".join(problems))
        return 1
    print("UI check passed: no exceptions on any tab.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
