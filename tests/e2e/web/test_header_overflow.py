"""1146×600 — chrome + every AG Grid header/cell must not clip."""

from __future__ import annotations

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright
from tests.e2e.web.nav import goto_app
from tests.e2e.web.test_layout_fill import FILL_MODULES, _prepare_module


@pytest.mark.e2e_web
def test_headers_buttons_no_overflow_1146(web_base_url: str) -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1146, "height": 600})
        goto_app(page, web_base_url)
        page.wait_for_selector("text=Undercurrent", timeout=15_000)
        page.get_by_test_id("theme-select").select_option("classic")
        page.get_by_test_id("lang-select").select_option("vi")
        page.get_by_test_id("context-date").fill("2026-11-19")
        page.get_by_test_id("context-slot").select_option("14:25")

        bad: list[dict] = []
        for mid in sorted(FILL_MODULES | {"batch", "pipeline", "riskOverview"}):
            _prepare_module(page, mid)
            page.wait_for_timeout(500)
            overs = page.evaluate(
                """() => {
                  const out = [];
                  const sels = [
                    '[data-testid="panel-title"] strong',
                    '[data-testid="pretrade-run"]',
                    '[data-testid^="nav-"] .uc-nav-label',
                    '[data-testid^="dock-tab-"]',
                    '.uc-dock-tab button',
                    'button.primary',
                  ];
                  for (const sel of sels) {
                    for (const el of document.querySelectorAll(sel)) {
                      const r = el.getBoundingClientRect();
                      if (r.width < 8 || r.height < 8) continue;
                      if (el.scrollWidth > el.clientWidth + 1) {
                        out.push({
                          kind: 'chrome',
                          sel,
                          text: (el.textContent || '').trim().slice(0, 80),
                          sw: el.scrollWidth,
                          cw: el.clientWidth,
                        });
                      }
                    }
                  }
                  // ALL AG Grid roots on the page (every module)
                  for (const root of document.querySelectorAll('.ag-theme-uc')) {
                    for (const el of root.querySelectorAll(
                      '.ag-header-cell-text, .ag-cell-value'
                    )) {
                      const r = el.getBoundingClientRect();
                      if (r.width < 8 || r.height < 8) continue;
                      const t = (el.textContent || '').trim();
                      if (!t || t === '—') continue;
                      // Wrapped explain cells: allow vertical growth; flag horizontal clip only
                      if (el.scrollWidth > el.clientWidth + 1) {
                        out.push({
                          kind: 'ag',
                          sel: el.className,
                          text: t.slice(0, 80),
                          sw: el.scrollWidth,
                          cw: el.clientWidth,
                        });
                      }
                    }
                  }
                  return out;
                }"""
            )
            for o in overs:
                o["module"] = mid
                bad.append(o)
        browser.close()
    assert not bad, f"overflow at 1146×600: {bad[:16]}"
