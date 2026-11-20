"""E2E matrix: all 8 modules in vi+Classic and en+Desk; screenshots under report/figures/web/."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright

MODULES = [
    "overview",
    "foreign",
    "book",
    "pretrade",
    "blotter",
    "portfolio",
    "batch",
    "method",
]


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
            elif mid == "portfolio":
                page.wait_for_selector("[data-testid='portfolio-panel']", timeout=15_000)
                page.wait_for_timeout(800)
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

    assert len(paths) == 16
    missing = [p for p in paths if not Path(p).is_file() or Path(p).stat().st_size < 1000]
    assert not missing, f"missing/empty screenshots: {missing}"
    print("SCREENSHOTS:")
    for p in paths:
        print(p)
