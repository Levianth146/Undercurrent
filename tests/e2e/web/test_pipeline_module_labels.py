"""Pipeline lock grid at 1146x600: module versions carry labels and nothing is cut off."""

from __future__ import annotations

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright
from tests.e2e.web.nav import goto_app, open_module

EXPECTED = {
    "vi": [
        "Phiên bản logic · Dựng thanh giá",
        "Phiên bản logic · Dòng ngoại (A)",
        "Phiên bản logic · Toàn vẹn sổ lệnh (B)",
    ],
    "en": [
        "Module logic · Bar builder",
        "Module logic · Foreign flow (A)",
        "Module logic · Book integrity (B)",
    ],
}

# Scroll the lock grid through all its rows; collect names and any horizontally cut text.
_SCAN = """async () => {
  const grid = document.querySelector('[data-testid="pipeline-locks-grid"]');
  const viewport = grid.querySelector('.ag-body-viewport');
  const names = new Set(), cut = new Set();
  const clipped = (el) => el.scrollWidth > el.clientWidth + 1;
  const scan = () => {
    for (const cell of grid.querySelectorAll('.ag-cell[col-id="name"]'))
      names.add(cell.innerText.trim());
    const texts = '.ag-cell[col-id="name"], .ag-cell[col-id="status"], .ag-header-cell-text';
    for (const el of grid.querySelectorAll(texts))
      if (clipped(el)) cut.add(el.innerText.trim());
  };
  const step = Math.max(28, Math.floor(viewport.clientHeight / 2));
  for (let y = 0; y <= viewport.scrollHeight; y += step) {
    viewport.scrollTop = y;
    await new Promise((r) => setTimeout(r, 60));
    scan();
  }
  viewport.scrollTop = 0;
  return { names: [...names], cut: [...cut] };
}"""


@pytest.mark.e2e_web
@pytest.mark.parametrize("lang", ["vi", "en"])
def test_pipeline_module_versions_are_labelled_and_fit(
    web_base_url: str, screenshot_dir, lang: str
) -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1146, "height": 600})
        goto_app(page, web_base_url)
        page.get_by_test_id("theme-select").select_option("classic")
        page.get_by_test_id("lang-select").select_option(lang)
        open_module(page, "pipeline")
        page.wait_for_selector(
            '[data-testid="pipeline-locks-grid"] .ag-cell[col-id="name"]', timeout=20_000
        )
        page.wait_for_timeout(500)
        seen = page.evaluate(_SCAN)
        page.screenshot(path=str(screenshot_dir / f"pipeline-modules-{lang}-1146.png"))
        browser.close()
    rows = [n for n in seen["names"] if n.startswith(EXPECTED[lang][0].split(" · ")[0])]
    assert sorted(rows) == sorted(EXPECTED[lang]), rows
    assert seen["cut"] == [], f"cut off at 1146x600: {seen['cut']}"
