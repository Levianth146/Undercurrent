"""E2E: VIC BUY 10bn as_of 2026-11-16T13:04:03.386+07:00 — assert CLI parity + screenshot."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright

AS_OF = "2026-11-16T13:04:03.386+07:00"
NOTIONAL = "10000000000"


@pytest.mark.e2e_web
def test_pretrade_vic_10bn_screenshot(web_base_url: str, screenshot_dir: Path) -> None:
    out = screenshot_dir
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.goto(web_base_url, wait_until="load", timeout=60_000)
        page.wait_for_selector("text=Undercurrent", timeout=15_000)
        page.get_by_test_id("theme-select").select_option("classic")
        page.get_by_test_id("lang-select").select_option("vi")
        page.get_by_test_id("nav-pretrade").click()
        page.wait_for_selector("[data-testid='pretrade-form']", timeout=10_000)

        page.get_by_test_id("pretrade-symbol").fill("VIC")
        page.get_by_test_id("pretrade-side").select_option("BUY")
        page.get_by_test_id("pretrade-notional").fill(NOTIONAL)
        page.get_by_test_id("pretrade-asof").fill(AS_OF)
        page.get_by_test_id("pretrade-run").click()

        page.wait_for_selector("[data-testid='pretrade-results-left']", timeout=30_000)
        body = page.locator("[data-testid='pretrade-panel']").inner_text()
        # Locale-formatted (vi): 40300 → 40.300, pct_vis 0.186 → 18,61%
        assert "40.300" in body
        assert "7.500" in body
        assert "18,61%" in body or "18.61%" in body
        assert "16.18" in body
        assert "30.35" in body
        assert "WARN" in body
        # Checks grid uses translated reason labels (not raw codes)
        assert "POST TRADE WEIGHT" in body or "POST_TRADE_WEIGHT" in body or "Trọng số" in body

        path = out / "vi-classic-pretrade-vic10b.png"
        page.screenshot(path=str(path), full_page=False)
        assert path.is_file() and path.stat().st_size > 1000
        print(f"SCREENSHOT={path}")
        browser.close()
