"""F009 round 10 — dual-viewport fill: no dead vertical gap; chart axes in viewport."""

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

# Dense analysis panels — assert fill + chart axes (batch/method are docs)
FILL_MODULES = {
    "overview",
    "foreign",
    "book",
    "dq",
    "pretrade",
    "blotter",
    "portfolio",
}

VIEWPORTS = [
    {"width": 1440, "height": 900, "tag": "1440"},
    {"width": 1920, "height": 1080, "tag": "1920"},
]


def _assert_panels_filled(page, *, max_unused_frac: float = 0.25) -> None:
    """No panel leaf has unused vertical gap > max_unused_frac of its height."""
    bad = page.evaluate(
        """(maxFrac) => {
          const status = document.querySelector('[data-testid="status-bar"]');
          const statusTop = status ? status.getBoundingClientRect().top : window.innerHeight;
          const sel = [
            '[data-testid$="-panel"]',
            '[data-testid="overview-panel"]',
            '[data-testid="dq-panel"]',
            '[data-testid="blotter-panel"]',
            '[data-testid="portfolio-panel"]',
            '[data-testid="book-panel"]',
            '[data-testid="pretrade-panel"]',
          ].join(', ');
          const panels = document.querySelectorAll(sel);
          const out = [];
          for (const panel of panels) {
            const pr = panel.getBoundingClientRect();
            if (pr.height < 80 || pr.bottom <= 0) continue;
            // Bottom of usable area (must stay above status bar)
            const usableBottom = Math.min(pr.bottom, statusTop);
            const usableH = usableBottom - pr.top;
            if (usableH < 80) continue;
            // Find deepest content bottom among children with height
            let contentBottom = pr.top;
            const walk = (el, depth) => {
              if (depth > 8) return;
              for (const c of el.children) {
                const r = c.getBoundingClientRect();
                if (r.height < 4 || r.width < 4) continue;
                contentBottom = Math.max(contentBottom, Math.min(r.bottom, usableBottom));
                walk(c, depth + 1);
              }
            };
            walk(panel, 0);
            const used = contentBottom - pr.top;
            const unusedFrac = usableH > 0 ? (usableH - used) / usableH : 0;
            if (unusedFrac > maxFrac + 0.001) {
              out.push({
                testid: panel.getAttribute('data-testid'),
                unusedFrac: Math.round(unusedFrac * 1000) / 1000,
                usableH: Math.round(usableH),
                used: Math.round(used),
              });
            }
          }
          return out;
        }""",
        max_unused_frac,
    )
    assert not bad, f"unused vertical gap > {max_unused_frac*100:.0f}%: {bad}"


def _assert_chart_axes_in_viewport(page) -> None:
    """ECharts canvas / chart-frame must sit fully above the status bar and in viewport."""
    bad = page.evaluate(
        """() => {
          const status = document.querySelector('[data-testid="status-bar"]');
          const statusTop = status ? status.getBoundingClientRect().top : window.innerHeight;
          const frames = document.querySelectorAll('[data-testid="chart-frame"]');
          const out = [];
          for (const fr of frames) {
            const r = fr.getBoundingClientRect();
            if (r.height < 40 || r.width < 40) continue;
            // Whole chart frame must be within viewport and above status
            if (r.bottom > statusTop + 1) {
              out.push({
                reason: 'under_status',
                bottom: Math.round(r.bottom),
                statusTop: Math.round(statusTop),
              });
            }
            if (r.top < 0 || r.left < 0) {
              out.push({
                reason: 'outside_top_left',
                top: Math.round(r.top),
                left: Math.round(r.left),
              });
            }
            if (r.right > window.innerWidth + 2) {
              out.push({
                reason: 'outside_right',
                right: Math.round(r.right),
                iw: window.innerWidth,
              });
            }
            // Axis labels live in canvas — ensure canvas bottom ≤ frame bottom ≤ status
            const canvas = fr.querySelector('canvas');
            if (canvas) {
              const cr = canvas.getBoundingClientRect();
              if (cr.bottom > statusTop + 1) {
                out.push({ reason: 'canvas_under_status', bottom: Math.round(cr.bottom) });
              }
            }
          }
          return out;
        }"""
    )
    assert not bad, f"chart axes / frame outside viewport: {bad}"


def _prepare_module(page, mid: str) -> None:
    page.get_by_test_id(f"nav-{mid}").click()
    if mid == "overview":
        page.wait_for_selector("[data-testid='overview-dq']", timeout=15_000)
        page.wait_for_timeout(600)
    elif mid == "foreign":
        page.wait_for_selector("[data-testid='foreign-ranking-grid']", timeout=15_000)
        page.wait_for_timeout(500)
        first = page.locator(
            "[data-testid='foreign-ranking-grid'] .ag-center-cols-container .ag-row"
        ).first
        if first.count():
            first.click()
            page.wait_for_timeout(700)
    elif mid == "book":
        page.wait_for_selector("[data-testid='book-ranking']", timeout=15_000)
        page.wait_for_timeout(500)
        first_evt = page.locator(
            "[data-testid='book-events'] .ag-center-cols-container .ag-row"
        ).first
        if first_evt.count():
            first_evt.click()
            page.wait_for_timeout(900)
    elif mid == "portfolio":
        page.wait_for_selector("[data-testid='portfolio-panel']", timeout=15_000)
        page.wait_for_timeout(800)
    elif mid == "dq":
        page.wait_for_selector("[data-testid='dq-panel']", timeout=15_000)
        page.wait_for_timeout(800)
    elif mid == "pretrade":
        page.wait_for_selector("[data-testid='pretrade-idle']", timeout=15_000)
        page.wait_for_timeout(600)
    elif mid == "blotter":
        page.wait_for_selector("[data-testid='blotter-panel']", timeout=15_000)
        page.wait_for_timeout(600)
    elif mid in ("batch", "method"):
        page.wait_for_timeout(500)
    else:
        page.wait_for_timeout(500)


@pytest.mark.e2e_web
def test_layout_fill_dual_viewport(web_base_url: str, screenshot_dir: Path) -> None:
    out = screenshot_dir
    paths: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for vp in VIEWPORTS:
            page = browser.new_page(viewport={"width": vp["width"], "height": vp["height"]})
            page.goto(web_base_url, wait_until="networkidle")
            page.wait_for_selector("text=Undercurrent", timeout=15_000)
            page.get_by_test_id("theme-select").select_option("classic")
            page.get_by_test_id("lang-select").select_option("vi")
            page.get_by_test_id("context-date").fill("2026-11-19")
            page.get_by_test_id("context-slot").select_option("10:30")
            page.wait_for_timeout(400)

            for mid in MODULES:
                _prepare_module(page, mid)
                if mid in FILL_MODULES:
                    _assert_chart_axes_in_viewport(page)
                    _assert_panels_filled(page, max_unused_frac=0.25)
                path = out / f"fill-{vp['tag']}-{mid}.png"
                page.screenshot(path=str(path), full_page=False)
                paths.append(str(path))

            page.close()
        browser.close()

    assert len(paths) == len(MODULES) * len(VIEWPORTS)
    missing = [p for p in paths if not Path(p).is_file() or Path(p).stat().st_size < 1000]
    assert not missing, f"missing/empty screenshots: {missing}"
    print("SCREENSHOTS:")
    for p in paths:
        print(p)
