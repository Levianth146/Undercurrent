"""F009 round 11 — dual-viewport fill: content bbox gaps; chart axes in viewport."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright
from tests.e2e.web.nav import goto_app, open_module
from tests.e2e.web.viewports import VIEWPORTS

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
    "pipeline",
    "riskOverview",
]

FILL_MODULES = {
    "overview",
    "foreign",
    "book",
    "dq",
    "pretrade",
    "blotter",
    "portfolio",
}



def _assert_panels_filled(page, *, max_unused_frac: float = 0.25) -> None:
    """Fail if any vertical gap between content boxes exceeds max_unused_frac of panel H.

    Measures *meaningful* content (canvas, grids, forms, text blocks) — not flex spacers.
    Merges Y intervals, then checks gaps between consecutive intervals and panel edges.
    """
    bad = page.evaluate(
        """(maxFrac) => {
          const status = document.querySelector('[data-testid="status-bar"]');
          const statusTop = status
            ? status.getBoundingClientRect().top
            : window.innerHeight;
          const panelSel = [
            '[data-testid="overview-panel"]',
            '[data-testid="dq-panel"]',
            '[data-testid="blotter-panel"]',
            '[data-testid="portfolio-panel"]',
            '[data-testid="book-panel"]',
            '[data-testid="pretrade-panel"]',
            '[data-testid="foreign-panel"]',
          ].join(', ');
          // Content selectors: real widgets, not empty flex wrappers
          const contentSel = [
            'canvas',
            '.ag-root-wrapper',
            '.uc-market-strip',
            '.uc-quick-read',
            '.uc-empty-one-line',
            '.uc-chart-toolbar',
            '[data-testid="overview-dq"]',
            '[data-testid="blotter-summary"]',
            '[data-testid="blotter-is-chart"]',
            '[data-testid="pretrade-form"]',
            '[data-testid="pretrade-result-layout"]',
            '[data-testid="pretrade-context-strip"]',
            '[data-testid="pretrade-results"]',
            '[data-testid="order-detail"]',
            '[data-testid="panel-title"]',
            'form',
            'table',
            'ul',
            'strong',
          ].join(', ');

          const out = [];
          for (const panel of document.querySelectorAll(panelSel)) {
            const pr = panel.getBoundingClientRect();
            if (pr.height < 80 || pr.bottom <= 0) continue;
            const top = pr.top;
            const bottom = Math.min(pr.bottom, statusTop);
            const H = bottom - top;
            if (H < 80) continue;

            const intervals = [];
            for (const el of panel.querySelectorAll(contentSel)) {
              const r = el.getBoundingClientRect();
              if (r.height < 6 || r.width < 6) continue;
              // Clip to panel
              const y0 = Math.max(r.top, top);
              const y1 = Math.min(r.bottom, bottom);
              if (y1 - y0 < 6) continue;
              intervals.push([y0, y1]);
            }
            if (!intervals.length) {
              out.push({
                testid: panel.getAttribute('data-testid'),
                reason: 'no_content',
                H: Math.round(H),
              });
              continue;
            }
            intervals.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
            // Merge overlapping / adjacent (8px slack for gap:8)
            const merged = [];
            for (const iv of intervals) {
              if (!merged.length || iv[0] > merged[merged.length - 1][1] + 8) {
                merged.push([iv[0], iv[1]]);
              } else {
                merged[merged.length - 1][1] = Math.max(
                  merged[merged.length - 1][1],
                  iv[1],
                );
              }
            }
            // Gaps: panel-top → first, between, last → panel-bottom
            const edges = [[top, top], ...merged, [bottom, bottom]];
            for (let i = 0; i < edges.length - 1; i++) {
              const gapTop = edges[i][1];
              const gapBot = edges[i + 1][0];
              const gap = gapBot - gapTop;
              const frac = gap / H;
              if (frac > maxFrac + 0.001) {
                out.push({
                  testid: panel.getAttribute('data-testid'),
                  unusedFrac: Math.round(frac * 1000) / 1000,
                  gapPx: Math.round(gap),
                  H: Math.round(H),
                  gapIndex: i,
                });
              }
            }
          }
          return out;
        }""",
        max_unused_frac,
    )
    assert not bad, f"vertical content gap > {max_unused_frac * 100:.0f}%: {bad}"


def _assert_no_section_overlap(page, *, mid: str = "") -> None:
    """No two panel-stack sections / [data-uc-section] boxes intersect."""
    bad = page.evaluate(
        """() => {
          const out = [];
          const panels = document.querySelectorAll(
            '[data-testid$="-panel"], [data-testid="overview-panel"]'
          );
          for (const panel of panels) {
            const pid = panel.getAttribute('data-testid') || '?';
            // Prefer explicit sections; else direct children of the stack
            // Only direct stack children / top-level sections (ignore nested
            // data-uc-section inside a section — those intentionally overlap parents).
            const stack = panel.classList.contains('uc-panel-stack')
              ? panel
              : panel.querySelector('.uc-panel-stack');
            let nodes = [];
            if (stack) {
              nodes = [...stack.children].filter(
                (el) => el.hasAttribute('data-uc-section') || el.getAttribute('data-testid'),
              );
              if (!nodes.length) {
                nodes = [...stack.querySelectorAll(':scope > [data-uc-section]')];
              }
              if (!nodes.length) nodes = [...stack.children];
            } else {
              nodes = [...panel.querySelectorAll(':scope > [data-uc-section]')];
            }
            const boxes = [];
            for (const el of nodes) {
              const r = el.getBoundingClientRect();
              if (r.height < 8 || r.width < 8) continue;
              boxes.push({
                el,
                name: el.getAttribute('data-uc-section')
                  || el.getAttribute('data-testid')
                  || el.className?.toString?.().slice(0, 40)
                  || el.tagName,
                t: r.top, b: r.bottom, l: r.left, r: r.right,
              });
            }
            for (let i = 0; i < boxes.length; i++) {
              for (let j = i + 1; j < boxes.length; j++) {
                const a = boxes[i], c = boxes[j];
                const overlapX = a.l < c.r - 1 && a.r > c.l + 1;
                const overlapY = a.t < c.b - 1 && a.b > c.t + 1;
                if (overlapX && overlapY) {
                  out.push({
                    panel: pid,
                    a: a.name, b: c.name,
                    aBox: { t: Math.round(a.t), b: Math.round(a.b) },
                    bBox: { t: Math.round(c.t), b: Math.round(c.b) },
                  });
                }
              }
            }
          }
          return out;
        }"""
    )
    assert not bad, f"section bounding boxes intersect [{mid}]: {bad}"


def _assert_chart_axes_in_viewport(page, *, mid: str = "") -> None:
    """Visible (unclipped) chart area must sit above the status bar.

    getBoundingClientRect ignores overflow:hidden ancestors — intersect with the
    scroll/clip parent so scrolled content that is painted-clipped does not fail.
    """
    bad = page.evaluate(
        """() => {
          const status = document.querySelector('[data-testid="status-bar"]');
          const statusTop = status
            ? status.getBoundingClientRect().top
            : window.innerHeight;
          const clipBottom = (el) => {
            let bottom = statusTop;
            let node = el.parentElement;
            while (node && node !== document.body) {
              const st = getComputedStyle(node);
              const oy = st.overflowY;
              if (oy === 'auto' || oy === 'scroll' || oy === 'hidden') {
                bottom = Math.min(bottom, node.getBoundingClientRect().bottom);
              }
              node = node.parentElement;
            }
            const dock = document.querySelector('[data-testid="dock-body"]');
            if (dock) bottom = Math.min(bottom, dock.getBoundingClientRect().bottom);
            return bottom;
          };
          const out = [];
          for (const fr of document.querySelectorAll('[data-testid="chart-frame"]')) {
            const r = fr.getBoundingClientRect();
            if (r.height < 40 || r.width < 40) continue;
            const title = (fr.querySelector('.uc-chart-toolbar span')?.textContent || '')
              .slice(0, 48);
            const panel = fr.closest('[data-testid^="dock-panel-"]');
            if (panel) {
              const pr = panel.getBoundingClientRect();
              if (pr.width < 40) continue;
            }
            const dockBottom = clipBottom(fr);
            // Visible portion of the frame
            const visTop = r.top;
            const visBottom = Math.min(r.bottom, dockBottom);
            if (visBottom - visTop < 8) continue; // fully clipped / scrolled away
            // Fail only if the *visible* bottom crosses status
            if (visBottom > statusTop + 2) {
              out.push({
                reason: 'under_status',
                title,
                bottom: Math.round(r.bottom),
                visBottom: Math.round(visBottom),
                top: Math.round(r.top),
                h: Math.round(r.height),
                dockBottom: Math.round(dockBottom),
                statusTop: Math.round(statusTop),
              });
            }
            if (r.top < 0 || r.left < 0) {
              out.push({
                reason: 'outside_top_left',
                title,
                top: Math.round(r.top),
                left: Math.round(r.left),
              });
            }
          }
          return out;
        }"""
    )
    assert not bad, f"chart axes / frame outside viewport [{mid}]: {bad}"


def _prepare_module(page, mid: str) -> None:
    open_module(page, mid)
    if mid == "overview":
        page.wait_for_selector("[data-testid='overview-dq']", timeout=15_000)
        page.wait_for_selector("[data-testid='market-strip']", timeout=15_000)
        page.wait_for_timeout(1200)
    elif mid == "foreign":
        page.wait_for_selector("[data-testid='foreign-ranking-grid']", timeout=15_000)
        page.wait_for_timeout(500)
        first = page.locator(
            "[data-testid='foreign-ranking-grid'] .ag-center-cols-container .ag-row"
        ).first
        if first.count():
            first.click()
            page.wait_for_selector(
                "[data-testid='foreign-detail-chart'] [data-uc-echarts='1']",
                timeout=15_000,
            )
            page.wait_for_timeout(900)
    elif mid == "book":
        page.wait_for_selector("[data-testid='book-ranking']", timeout=15_000)
        page.wait_for_timeout(1200)
        # Prefer a ranking row so the 1m chart mounts; else first event
        first_rank = page.locator(
            "[data-testid='book-ranking'] .ag-center-cols-container .ag-row"
        ).first
        if first_rank.count():
            first_rank.click()
            page.wait_for_timeout(900)
        else:
            first_evt = page.locator(
                "[data-testid='book-events'] .ag-center-cols-container .ag-row"
            ).first
            if first_evt.count():
                first_evt.click()
                page.wait_for_timeout(900)
    elif mid == "portfolio":
        page.wait_for_selector("[data-testid='portfolio-panel']", timeout=15_000)
        page.wait_for_timeout(900)
    elif mid == "dq":
        page.wait_for_selector("[data-testid='dq-panel']", timeout=15_000)
        page.wait_for_timeout(900)
    elif mid == "pretrade":
        page.wait_for_selector("[data-testid='pretrade-result-layout']", timeout=20_000)
        page.wait_for_timeout(1200)
    elif mid == "blotter":
        page.wait_for_selector("[data-testid='blotter-panel']", timeout=15_000)
        page.wait_for_selector("[data-testid='blotter-grid']", timeout=15_000)
        # Prefer a FILLED row so order-detail mounts with TCA
        filled = page.locator(
            "[data-testid='blotter-grid'] .ag-center-cols-container .ag-row"
        ).filter(has_text="FILLED").first
        if filled.count():
            filled.click()
        # Outer wrapper always mounts when an order is selected; detail may still load.
        page.wait_for_selector(
            "[data-testid='blotter-order-detail'], [data-testid='order-detail']",
            timeout=20_000,
        )
        page.wait_for_timeout(800)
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
            page = browser.new_page(
                viewport={"width": vp["width"], "height": vp["height"]}
            )
            goto_app(page, web_base_url)
            page.wait_for_selector("text=Undercurrent", timeout=15_000)
            page.get_by_test_id("theme-select").select_option("classic")
            page.get_by_test_id("lang-select").select_option("vi")
            page.get_by_test_id("context-date").fill("2026-11-19")
            page.get_by_test_id("context-slot").select_option("10:30")
            page.wait_for_timeout(400)

            for mid in MODULES:
                _prepare_module(page, mid)
                if mid in FILL_MODULES:
                    _assert_no_section_overlap(page, mid=mid)
                    _assert_chart_axes_in_viewport(page, mid=mid)
                    _assert_panels_filled(page, max_unused_frac=0.25)
                path = out / f"fill-{vp['tag']}-{mid}.png"
                page.screenshot(path=str(path), full_page=False)
                paths.append(str(path))

            page.close()
        browser.close()

    assert len(paths) == len(MODULES) * len(VIEWPORTS)
    missing = [
        p for p in paths if not Path(p).is_file() or Path(p).stat().st_size < 1000
    ]
    assert not missing, f"missing/empty screenshots: {missing}"
    print("SCREENSHOTS:")
    for p in paths:
        print(p)
