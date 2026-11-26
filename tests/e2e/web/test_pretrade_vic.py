"""E2E: VIC BUY 10 tỷ at 16/11 13:30 — panel matches POST /v1/pretrade + screenshot."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright
from tests.e2e.web.nav import goto_app, open_module

DATE = "2026-11-16"
SLOT = "13:30"
AS_OF = f"{DATE}T{SLOT}:00+07:00"
NOTIONAL = "10000000000"


def _vi_int(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def _vi_2dp(x: float) -> str:
    return f"{x:.2f}".replace(".", ",")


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
        page.get_by_test_id("context-date").fill(DATE)
        page.get_by_test_id("context-slot").select_option(SLOT)
        open_module(page, "pretrade")
        page.wait_for_selector("[data-testid='pretrade-form']", timeout=10_000)
        assert page.get_by_test_id("pretrade-eval-time").inner_text() == "16/11/2026 13:30"

        page.get_by_test_id("pretrade-symbol").fill("VIC")
        page.get_by_test_id("pretrade-side").select_option("BUY")
        page.get_by_test_id("pretrade-notional").fill(NOTIONAL)
        assert page.get_by_test_id("pretrade-notional").input_value() == "10.000.000.000"
        page.get_by_test_id("pretrade-run").click()

        api = page.evaluate(
            """async (asOf) => {
              const r = await fetch('/v1/pretrade', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({symbol: 'VIC', side: 'BUY', as_of: asOf,
                  portfolio: 'sim_default', rho: 0.1, notional: '10000000000'}),
              });
              return (await r.json()).data;
            }""",
            AS_OF,
        )
        q = _vi_int(int(api["Q"]))
        lo, hi = (_vi_2dp(float(x)) for x in api["impact_bps"])
        page.wait_for_function(
            """([q, lo, hi]) => {
              const el = document.querySelector("[data-testid='pretrade-panel']");
              const t = el ? el.innerText : "";
              return t.includes(q) && t.includes(lo) && t.includes(hi);
            }""",
            arg=[q, lo, hi],
            timeout=30_000,
        )
        path = out / "vi-classic-pretrade-vic10b.png"
        page.screenshot(path=str(path), full_page=False)
        assert path.is_file() and path.stat().st_size > 1000
        print(f"SCREENSHOT={path}")
        browser.close()
