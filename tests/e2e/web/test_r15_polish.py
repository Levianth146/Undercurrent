"""F009 round 15 — axis kinds, grid viewport width, blotter quick-read, screenshots."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright

SHOT_MODULES = ["overview", "foreign", "book", "dq", "blotter"]
VIEWPORTS = [
    {"width": 1440, "height": 900, "tag": "1440"},
    {"width": 1920, "height": 1080, "tag": "1920"},
]


_AG_GRID_WIDTH_JS = """(ids) => {
  const out = [];
  const panels = document.querySelectorAll('[data-testid$="-panel"]');
  for (const panel of panels) {
    const pr = panel.getBoundingClientRect();
    if (pr.width < 200) continue;
    for (const id of ids) {
      const host = panel.querySelector('[data-testid=\"' + id + '\"]');
      if (!host) continue;
      const root = host.querySelector('.ag-root-wrapper') || host;
      const r = root.getBoundingClientRect();
      if (r.height < 40 || r.width < 40) continue;
      const frac = r.width / pr.width;
      if (frac < 0.90) {
        out.push({
          panel: panel.getAttribute('data-testid'),
          testid: id,
          frac: Math.round(frac * 1000) / 1000,
          gridW: Math.round(r.width),
          panelW: Math.round(pr.width),
        });
      }
    }
  }
  return out;
}"""


_ADJACENT_TICK_JS = """() => {
  const out = [];
  for (const host of document.querySelectorAll('[data-uc-echarts="1"]')) {
    const chart = host.__ucEcharts;
    if (!chart || !chart.getModel) continue;
    const title = (host.closest('[data-testid="chart-frame"]')
      ?.querySelector('.uc-chart-toolbar span')?.textContent || '?').slice(0, 40);
    const zr = chart.getZr();
    if (!zr?.storage?.getDisplayList) continue;
    // Collect y-axis tick labels roughly (numeric / compact) sorted by y
    const ticks = [];
    for (const el of zr.storage.getDisplayList(true)) {
      if (!el || el.ignore) continue;
      const label = String((el.style && el.style.text) || '');
      if (!label || label.length > 24) continue;
      if (!/[\\d]/.test(label)) continue;
      // skip times HH:MM
      if (/^\\d{1,2}:\\d{2}/.test(label)) continue;
      let box;
      try {
        box = el.getBoundingRect().clone
          ? el.getBoundingRect().clone()
          : el.getBoundingRect();
        if (box && el.transform && box.applyTransform) box.applyTransform(el.transform);
      } catch (_) { continue; }
      if (!box || box.width < 2) continue;
      ticks.push({ label, x: box.x, y: box.y, w: box.width });
    }
    // Group into left/right by x cluster
    ticks.sort((a, b) => a.x - b.x || a.y - b.y);
    const left = ticks.filter((t) => t.x < 80).sort((a, b) => a.y - b.y);
    const right = ticks.filter((t) => t.x > (host.getBoundingClientRect().width - 100))
      .sort((a, b) => a.y - b.y);
    for (const group of [left, right]) {
      for (let i = 1; i < group.length; i++) {
        if (group[i].label === group[i - 1].label) {
          out.push({ title, label: group[i].label, side: group === left ? 'L' : 'R' });
        }
      }
    }
  }
  return out;
}"""


def _open(page, mid: str) -> None:
    page.get_by_test_id(f"nav-{mid}").click()
    page.wait_for_timeout(400)
    if mid == "foreign":
        page.wait_for_selector("[data-testid='foreign-ranking-grid']", timeout=15_000)
        page.wait_for_timeout(500)
        first = page.locator(
            "[data-testid='foreign-ranking-grid'] .ag-center-cols-container .ag-row"
        ).first
        if first.count():
            first.click()
            page.wait_for_timeout(600)
    elif mid == "book":
        page.wait_for_selector("[data-testid='book-events']", timeout=15_000)
        page.wait_for_timeout(500)
        first = page.locator(
            "[data-testid='book-events'] .ag-center-cols-container .ag-row"
        ).first
        if first.count():
            first.click()
            page.wait_for_timeout(700)
    elif mid == "blotter":
        page.wait_for_selector("[data-testid='order-detail']", timeout=15_000)
        page.wait_for_timeout(800)
    elif mid == "dq":
        page.wait_for_selector("[data-testid='dq-kpi']", timeout=15_000)
        page.wait_for_timeout(500)
    else:
        page.wait_for_timeout(600)


@pytest.mark.e2e_web
def test_r15_grids_ticks_screenshots(web_base_url: str, screenshot_dir: Path) -> None:
    out = screenshot_dir
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for vp in VIEWPORTS:
            page = browser.new_page(
                viewport={"width": vp["width"], "height": vp["height"]}
            )
            page.goto(web_base_url, wait_until="networkidle")
            page.wait_for_selector("text=Undercurrent", timeout=15_000)
            page.get_by_test_id("theme-select").select_option("classic")
            page.get_by_test_id("lang-select").select_option("vi")
            page.get_by_test_id("context-date").fill("2026-11-19")
            page.get_by_test_id("context-slot").select_option("10:30")

            for mid in SHOT_MODULES:
                _open(page, mid)

                if mid in ("foreign", "book", "dq"):
                    ids = {
                        "foreign": ["foreign-ranking-grid"],
                        "book": ["book-events", "book-ranking"],
                        "dq": ["dq-per-symbol"],
                    }[mid]
                    bad = page.evaluate(_AG_GRID_WIDTH_JS, ids)
                    assert not bad, f"AG Grid viewport < 90% panel [{mid} {vp['tag']}]: {bad}"

                if mid in ("overview", "book", "blotter"):
                    dup = page.evaluate(_ADJACENT_TICK_JS)
                    assert not dup, f"duplicate adjacent ticks [{mid}]: {dup}"

                if mid == "blotter":
                    qr = page.get_by_test_id("quick-read").inner_text()
                    assert "bps" in qr.lower()
                    # vi decimal comma in band or IS
                    assert "," in qr or "—" in qr
                    # conclusion should not be mono-only — label present
                    assert "Kết luận" in qr or "Conclusion" in qr

                if mid == "dq":
                    # header not truncated to Khung/phút alone without space word
                    hdr = page.evaluate(
                        """() => {
                          const cells = [...document.querySelectorAll('.ag-header-cell-text')];
                          return cells.map((c) => c.textContent || '');
                        }"""
                    )
                    assert any("Khung mỗi phút" in h or "Frames/min" in h for h in hdr), hdr

                path = out / f"r15-{vp['tag']}-vi-classic-{mid}.png"
                page.screenshot(path=str(path), full_page=False)
                assert path.stat().st_size > 5_000

            page.close()
        browser.close()
