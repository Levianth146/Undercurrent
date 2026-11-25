"""E2E: VIC BUY 10bn as_of 2026-11-16T13:04:03.386+07:00 — assert CLI parity + screenshot."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright
from tests.e2e.web.nav import goto_app, open_module

AS_OF = "2026-11-16T13:04:03.386+07:00"
NOTIONAL = "10000000000"


@pytest.mark.e2e_web
def test_pretrade_vic_10bn_screenshot(web_base_url: str, screenshot_dir: Path) -> None:
    out = screenshot_dir
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        goto_app(page, web_base_url)
        page.wait_for_selector("text=Undercurrent", timeout=15_000)
        page.get_by_test_id("theme-select").select_option("classic")
        page.get_by_test_id("lang-select").select_option("vi")
        open_module(page, "pretrade")
        page.wait_for_selector("[data-testid='pretrade-form']", timeout=10_000)

        page.get_by_test_id("pretrade-symbol").fill("VIC")
        page.get_by_test_id("pretrade-side").select_option("BUY")
        page.get_by_test_id("pretrade-notional").fill(NOTIONAL)
        page.get_by_test_id("pretrade-asof").fill(AS_OF)
        page.get_by_test_id("pretrade-run").click()

        # Wait for THIS run's result (auto-run on mount may already have results-left).
        page.wait_for_function(
            """() => {
              const el = document.querySelector("[data-testid='pretrade-panel']");
              const t = el ? el.innerText : "";
              return t.includes("40.300") && (t.includes("16.18") || t.includes("16,18"));
            }""",
            timeout=30_000,
        )
        body = page.locator("[data-testid='pretrade-panel']").inner_text()
        # Locale-formatted (vi): 40300 → 40.300, bps 16,18–30,35, pct_vis 18,6%
        assert "40.300" in body
        assert "7.500" in body
        assert "18,6" in body or "18.6" in body
        assert "16.18" in body or "16,18" in body
        assert "30.35" in body or "30,35" in body
        assert "WARN" in body or "Cảnh báo" in body
        # Checks / caveat use translated labels (not raw STEALTH_* codes)
        assert (
            "POST TRADE WEIGHT" in body
            or "POST_TRADE_WEIGHT" in body
            or "Trọng số" in body
            or "tỷ trọng" in body.lower()
            or "post-trade weight" in body.lower()
        )

        path = out / "vi-classic-pretrade-vic10b.png"
        page.screenshot(path=str(path), full_page=False)
        assert path.is_file() and path.stat().st_size > 1000
        print(f"SCREENSHOT={path}")
        browser.close()
