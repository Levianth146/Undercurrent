"""E2E matrix: all modules in vi+Classic and en+Desk; screenshots under report/figures/web/."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright

MODULES = [
    "overview",
    "foreign",
    "book",
    "dq",
    "pretrade",
    "blotter",
    "portfolio",
    "batch",
    "method",
]


def _assert_no_clipped_headers(page) -> None:
    """At 1440px, no AG Grid header cell text should be visually truncated (ellipsis)."""
    clipped = page.evaluate(
        """() => {
          const out = [];
          const hdr = '.ag-header-cell-text, .ag-header-cell-label';
          for (const el of document.querySelectorAll(hdr)) {
            const t = (el.textContent || '').trim();
            if (!t) continue;
            // scrollWidth > clientWidth means truncated
            if (el.scrollWidth > el.clientWidth + 1) {
              out.push(t);
            }
          }
          return out;
        }"""
    )
    assert not clipped, f"clipped AG Grid headers at 1440px: {clipped}"


@pytest.mark.e2e_web
def test_all_modules_vi_classic_and_en_desk(web_base_url: str, screenshot_dir: Path) -> None:
    out = screenshot_dir
    paths: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.goto(web_base_url, wait_until="networkidle")
        page.wait_for_selector("text=Undercurrent", timeout=15_000)

        page.get_by_test_id("theme-select").select_option("classic")
        page.get_by_test_id("lang-select").select_option("vi")
        page.wait_for_timeout(400)

        page.get_by_test_id("context-date").fill("2026-11-19")
        page.get_by_test_id("context-slot").select_option("10:30")

        for mid in MODULES:
            page.get_by_test_id(f"nav-{mid}").click()
            if mid == "overview":
                page.wait_for_selector("[data-testid='overview-dq']", timeout=15_000)
                page.wait_for_timeout(800)
                _assert_no_clipped_headers(page)
            elif mid == "foreign":
                page.wait_for_selector("[data-testid='foreign-ranking-grid']", timeout=15_000)
                page.wait_for_timeout(600)
                _assert_no_clipped_headers(page)
            elif mid == "book":
                page.wait_for_selector("[data-testid='book-ranking']", timeout=15_000)
                page.wait_for_timeout(500)
                # Select first event row so 1m timeline + markers render
                first_evt = page.locator(
                    "[data-testid='book-events'] .ag-center-cols-container .ag-row"
                ).first
                if first_evt.count():
                    first_evt.click()
                    page.wait_for_timeout(900)
                _assert_no_clipped_headers(page)
            elif mid == "portfolio":
                page.wait_for_selector("[data-testid='portfolio-panel']", timeout=15_000)
                page.wait_for_timeout(800)
                _assert_no_clipped_headers(page)
            elif mid == "dq":
                page.wait_for_selector("[data-testid='dq-panel']", timeout=15_000)
                page.wait_for_timeout(800)
            elif mid == "pretrade":
                page.wait_for_selector("[data-testid='pretrade-idle']", timeout=15_000)
                page.wait_for_timeout(600)
            else:
                page.wait_for_timeout(600)
            path = out / f"vi-classic-{mid}.png"
            page.screenshot(path=str(path), full_page=False)
            paths.append(str(path))

        page.get_by_test_id("theme-select").select_option("desk")
        page.get_by_test_id("lang-select").select_option("en")
        page.wait_for_timeout(500)

        for mid in MODULES:
            page.get_by_test_id(f"nav-{mid}").click()
            page.wait_for_timeout(600)
            path = out / f"en-desk-{mid}.png"
            page.screenshot(path=str(path), full_page=False)
            paths.append(str(path))

        browser.close()

    assert len(paths) == len(MODULES) * 2
    missing = [p for p in paths if not Path(p).is_file() or Path(p).stat().st_size < 1000]
    assert not missing, f"missing/empty screenshots: {missing}"
    print("SCREENSHOTS:")
    for p in paths:
        print(p)
