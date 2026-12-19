"""Capture real pages of a running console and report errors and horizontal overflow.

python scripts/screenshots.py http://localhost:8511 docs/screenshots     (needs playwright and Microsoft Edge)
"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

PAGES = ["overview", "incidents", "quality", "runs", "recovery", "audit", "lineage", "about"]


def settle(page) -> None:
    page.wait_for_selector("h1", timeout=90000)
    page.wait_for_timeout(1500)
    page.wait_for_function("!document.querySelector('[data-testid=\"stStatusWidget\"]')", timeout=90000)
    page.wait_for_timeout(1500)


def check(page, name: str) -> None:
    errors = page.locator('[data-testid="stException"], [data-testid="stAlertContentError"]').count()
    overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
    print(f"{name}: errors={errors} horizontal_overflow_px={max(overflow, 0)}")


def main(base: str, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        for width, height, suffix, names in ((1440, 1100, "", PAGES), (900, 1100, "-tablet", ["incidents"]),
                                             (420, 900, "-narrow", ["overview", "incidents"])):
            page = browser.new_page(viewport={"width": width, "height": height})
            for name in names:
                page.goto(f"{base}/{'' if name == 'overview' else name}")
                settle(page)
                # Streamlit scrolls inside its own container, so grow the window to capture everything,
                # then give charts and tables time to redraw at the new size.
                tall = page.evaluate("document.querySelector('[data-testid=\"stMain\"]').scrollHeight")
                page.set_viewport_size({"width": width, "height": min(max(tall, height), 3200)})
                page.wait_for_timeout(6000)
                page.screenshot(path=str(out / f"{name}{suffix}.png"))
                check(page, name + suffix)
                page.set_viewport_size({"width": width, "height": height})
            page.close()
        browser.close()


if __name__ == "__main__":
    main(sys.argv[1].rstrip("/"), Path(sys.argv[2]))
