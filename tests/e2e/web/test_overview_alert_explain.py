"""Golden e2e: Overview alerts grid shows VIC/MSN/HPG/SHB explain at 19/11 14:25."""

from __future__ import annotations

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright
from tests.e2e.web.nav import goto_app, open_module


@pytest.mark.e2e_web
def test_overview_alert_explain_vic_msn_hpg_shb(web_base_url: str) -> None:
    # Labelled-side CUSUM run (S=0 start) — not 1-min hysteresis/opposite-leg windows.
    expect = {
        "VIC": ("15 phút", "bán ròng"),
        # bars-v2: 82 → 81. Restored 10:24 / 13:02 bars and the 13:01 lunch publication
        # shift the same-session baseline, so S⁻ is 0 at 13:05 and the run starts later.
        "MSN": ("81 phút", "bán ròng"),
        "HPG": ("31 phút", "bán ròng"),
        "SHB": ("17 phút", "bán ròng"),
    }
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1366, "height": 768})
        goto_app(page, web_base_url)
        page.wait_for_selector("text=Undercurrent", timeout=15_000)
        page.get_by_test_id("theme-select").select_option("classic")
        page.get_by_test_id("lang-select").select_option("vi")
        page.get_by_test_id("context-date").fill("2026-11-19")
        page.get_by_test_id("context-slot").select_option("14:25")
        open_module(page, "overview")
        page.wait_for_selector("[data-testid='alerts-feed']", timeout=20_000)
        page.wait_for_function(
            """() => {
              const el = document.querySelector('[data-testid="alerts-feed"]');
              return el && (el.innerText || '').length > 40;
            }""",
            timeout=20_000,
        )

        found = page.evaluate(
            """(syms) => {
              const viewport = document.querySelector(
                '[data-testid="alerts-feed"] .ag-body-viewport'
              );
              const root = document.querySelector('[data-testid="alerts-feed"]');
              if (!root) return {};
              const hit = {};
              const scan = () => {
                const t = root.innerText || '';
                for (const s of syms) {
                  if (!t.includes(s)) continue;
                  const lines = t.split('\\n').filter((ln) => ln.includes(s));
                  const chunk = lines.join(' | ');
                  hit[s] = hit[s] ? hit[s] + ' || ' + chunk : chunk;
                }
              };
              scan();
              if (viewport) {
                const max = Math.max(viewport.scrollHeight - viewport.clientHeight, 0);
                const step = Math.max(40, Math.floor(viewport.clientHeight / 2) || 40);
                for (let y = 0; y <= max; y += step) {
                  viewport.scrollTop = y;
                  scan();
                }
                viewport.scrollTop = 0;
              }
              return hit;
            }""",
            list(expect.keys()),
        )

        missing = [s for s in expect if s not in found]
        assert not missing, f"symbols not in Overview grid after scroll: {missing}; got={found}"

        for sym, (mins, mirror) in expect.items():
            blob = found[sym]
            assert mins in blob, f"{sym}: expected {mins!r} in {blob[:240]!r}"
            assert (
                mirror in blob
                or "bán ròng" in blob
                or "Phân phối" in blob
                or "phân phối" in blob.lower()
            ), f"{sym}: expected sell/DIST explain in {blob[:240]!r}"

        browser.close()
