"""E2E: pre-trade symbol picker, pre-trade layout without overlaps, Back-office portfolio list."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import Page, expect, sync_playwright
from tests.e2e.web.nav import goto_app
from tests.e2e.web.viewports import VIEWPORTS

# Every pair of these boxes must be disjoint (nested pairs excepted), and each must stay
# inside the pre-trade result layout when it belongs to it.
OVERLAP_JS = """() => {
  const panel = document.querySelector("[data-testid='pretrade-panel']");
  const row = panel.querySelector('.uc-pretrade-layout-row');
  const sel = ['.uc-chart-toolbar', '.uc-chart-body', 'button',
    "[data-testid='pretrade-form']", "[data-testid='pretrade-sim-explainer']"].join(',');
  const els = [...panel.querySelectorAll(sel)].filter((e) => {
    const b = e.getBoundingClientRect();
    return b.width > 1 && b.height > 1 && !e.closest('.ag-theme-uc, .uc-combobox-list');
  });
  const name = (e) => (e.dataset.testid || e.className || e.tagName) + ' «' +
    (e.innerText || '').trim().slice(0, 24).replace(/\\n/g, ' ') + '»';
  const out = [];
  const rb = row.getBoundingClientRect();
  for (const e of els) {
    const b = e.getBoundingClientRect();
    if (row.contains(e) && (b.top < rb.top - 1 || b.bottom > rb.bottom + 1)) {
      out.push(`escapes layout row: ${name(e)}`);
    }
  }
  for (let i = 0; i < els.length; i++) {
    for (let j = i + 1; j < els.length; j++) {
      const a = els[i], c = els[j];
      if (a.contains(c) || c.contains(a)) continue;
      const x = a.getBoundingClientRect(), y = c.getBoundingClientRect();
      const w = Math.min(x.right, y.right) - Math.max(x.left, y.left);
      const h = Math.min(x.bottom, y.bottom) - Math.max(x.top, y.top);
      if (w > 1 && h > 1) out.push(`${name(a)} × ${name(c)}`);
    }
  }
  return out;
}"""


def _open(page: Page, base: str, path: str, lang: str) -> None:
    goto_app(page, base, path)
    page.get_by_test_id("lang-select").select_option(lang)


def _shot_sections(page: Page, out: Path, stem: str) -> None:
    """Scroll the dock panel through the page and capture each screenful."""
    panel = page.locator(".uc-dock-panel").first
    total, view = panel.evaluate("e => [e.scrollHeight, e.clientHeight]")
    for n, top in enumerate(range(0, total, max(view - 40, 200))):
        panel.evaluate("(e, y) => { e.scrollTop = y }", top)
        page.wait_for_timeout(300)
        page.screenshot(path=str(out / f"{stem}-{n}.png"))
    panel.evaluate("e => { e.scrollTop = 0 }")


@pytest.mark.e2e_web
@pytest.mark.parametrize("vp", VIEWPORTS, ids=lambda v: str(v["tag"]))
@pytest.mark.parametrize("lang", ["vi", "en"])
def test_pretrade_layout_has_no_overlap(
    web_base_url: str, screenshot_dir: Path, vp: dict, lang: str
) -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": vp["width"], "height": vp["height"]})
        _open(page, web_base_url, "/app/front/pretrade", lang)
        page.wait_for_selector("[data-testid='pretrade-submit']", timeout=30_000)
        page.wait_for_selector("[data-testid='pretrade-cost-surface'] canvas", timeout=30_000)
        page.wait_for_timeout(500)
        assert page.evaluate(OVERLAP_JS) == []
        _shot_sections(page, screenshot_dir, f"fix-pretrade-{lang}-{vp['tag']}")

        # Without a result the form column is short, so the layout row is at its smallest.
        page.route("**/v1/pretrade", lambda route: route.abort())
        page.reload()
        page.wait_for_selector("[data-testid='pretrade-cost-surface'] canvas", timeout=30_000)
        page.wait_for_timeout(500)
        expect(page.get_by_test_id("pretrade-submit")).to_have_count(0)
        assert page.evaluate(OVERLAP_JS) == []
        browser.close()


@pytest.mark.e2e_web
@pytest.mark.parametrize("vp", [VIEWPORTS[0], VIEWPORTS[-1]], ids=lambda v: str(v["tag"]))
@pytest.mark.parametrize("lang", ["vi", "en"])
def test_pretrade_symbol_dropdown_and_type_ahead(
    web_base_url: str, screenshot_dir: Path, vp: dict, lang: str
) -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": vp["width"], "height": vp["height"]})
        _open(page, web_base_url, "/app/front/pretrade", lang)
        page.wait_for_selector("[data-testid='pretrade-submit']", timeout=30_000)
        symbols = page.evaluate("async () => (await (await fetch('/v1/symbols')).json()).data")
        box = page.get_by_test_id("pretrade-symbol")
        options = page.get_by_test_id("pretrade-symbol-list").get_by_role("option")

        # Click: the whole universe, with the current symbol highlighted and in view.
        box.click()
        expect(options).to_have_count(len(symbols))
        current = page.get_by_test_id("pretrade-symbol-option-VIC")
        expect(current).to_have_attribute("aria-selected", "true")
        expect(current).to_be_in_viewport()
        page.screenshot(path=str(screenshot_dir / f"fix-combobox-{lang}-{vp['tag']}.png"))
        # Typing replaces the selected text and narrows the list.
        page.keyboard.type("vn")
        expect(page.get_by_test_id("pretrade-symbol-option-VNM")).to_be_visible()
        assert options.count() < len(symbols)
        page.keyboard.press("Escape")
        expect(options).to_have_count(0)
        assert box.input_value() == "VIC"

        # The arrow button opens and closes the same list.
        toggle = page.get_by_test_id("pretrade-symbol-toggle")
        toggle.click()
        expect(options).to_have_count(len(symbols))
        expect(box).to_be_focused()
        toggle.click()
        expect(options).to_have_count(0)
        toggle.click()
        page.get_by_test_id("pretrade-symbol-option-VNM").click()
        assert box.input_value() == "VNM"
        expect(options).to_have_count(0)
        browser.close()


OTHER_CODE = "growth_fixture"


def _mock_second_portfolio(page: Page) -> None:
    def listing(route) -> None:
        body = route.fetch().json()
        body["data"] = [*body["data"], {"code": OTHER_CODE, "name": "Fixture book"}]
        route.fulfill(body=json.dumps(body), content_type="application/json")

    def detail(route) -> None:
        body = {
            "mode": "REPLAY",
            "source": "NEO",
            "quality": "OK",
            "data_as_of": None,
            "data": {
                "code": OTHER_CODE,
                "name": "Fixture book",
                "cash_vnd": "1500000000",
                "holdings": [],
                "last_fill_ts": None,
            },
        }
        route.fulfill(body=json.dumps(body), content_type="application/json")

    page.route("**/v1/portfolios", listing)
    page.route(f"**/v1/portfolio/{OTHER_CODE}?*", detail)


@pytest.mark.e2e_web
@pytest.mark.parametrize("vp", [VIEWPORTS[0], VIEWPORTS[-1]], ids=lambda v: str(v["tag"]))
@pytest.mark.parametrize("lang", ["vi", "en"])
def test_back_office_lists_every_portfolio(
    web_base_url: str, screenshot_dir: Path, vp: dict, lang: str
) -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": vp["width"], "height": vp["height"]})
        _mock_second_portfolio(page)
        _open(page, web_base_url, "/app/back/portfolio", lang)
        grid = page.get_by_test_id("portfolio-list")
        rows = grid.locator(".ag-center-cols-container .ag-row")
        expect(rows).to_have_count(2, timeout=30_000)
        # The stored portfolio name is English seed text: the list shows the code only.
        expect(grid).not_to_contain_text("Simulated demo portfolio")
        main = rows.filter(has_text="sim_default")
        # Full VND integer; the unit is in the column header.
        grouped = r"^\d{1,3}(,\d{3}){3}$" if lang == "en" else r"^\d{1,3}(\.\d{3}){3}$"
        expect(main.locator("[col-id='cash_vnd']")).to_have_text(re.compile(grouped))
        expect(main.locator("[col-id='positions']")).to_contain_text("VIC")
        expect(main.locator("[col-id='last_fill_ts']")).to_contain_text("2026")
        other = rows.filter(has_text=OTHER_CODE)
        none_held = "No positions" if lang == "en" else "Không có vị thế"
        no_fill = "No simulated fills" if lang == "en" else "Chưa có lệnh khớp"
        expect(other.locator("[col-id='positions']")).to_contain_text(none_held)
        expect(other.locator("[col-id='last_fill_ts']")).to_contain_text(no_fill)
        # Read-only: no inputs or action buttons in the list.
        assert grid.locator("input:visible, button:visible, select").count() == 0
        # The list is as tall as its rows (no blank block pushing the detail view down).
        body = grid.locator(".ag-center-cols-viewport").bounding_box()
        last = rows.last.bounding_box()
        assert body and last
        assert body["y"] + body["height"] - (last["y"] + last["height"]) <= 4
        # No horizontal clipping of the list.
        assert grid.evaluate(
            "e => { const v = e.querySelector('.ag-center-cols-viewport');"
            " return v.scrollWidth - v.clientWidth }"
        ) <= 1
        page.screenshot(path=str(screenshot_dir / f"fix-portfolio-list-{lang}-{vp['tag']}.png"))
        browser.close()
