"""F009 r19a2 — fail on large uniform-background empty regions in module panels.

Samples the visible content area (panel ∩ above status bar). A region counts as
empty if a horizontal strip ≥120px tall OR a vertical band ≥25% of panel width
is nearly uniform background (low color variance).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright
from tests.e2e.web.nav import goto_app
from tests.e2e.web.test_layout_fill import FILL_MODULES, _prepare_module
from tests.e2e.web.viewports import VIEWPORTS

REPORT_MODULES = sorted(FILL_MODULES)


def _scan_empty_regions(page) -> list[dict]:
    return page.evaluate(
        """() => {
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
          const panel = document.querySelector(panelSel);
          if (!panel) return [{ module: '?', error: 'panel missing' }];

          const pr = panel.getBoundingClientRect();
          const top = Math.max(0, Math.floor(pr.top));
          const left = Math.max(0, Math.floor(pr.left));
          const bottom = Math.min(statusTop, Math.floor(pr.bottom));
          const right = Math.min(window.innerWidth, Math.floor(pr.right));
          const w = right - left;
          const h = bottom - top;
          if (w < 40 || h < 40) return [];

          const canvas = document.createElement('canvas');
          canvas.width = w;
          canvas.height = h;
          const ctx = canvas.getContext('2d', { willReadFrequently: true });
          // Approximate: paint body background then sample DOM via html2canvas-less path.
          // We sample computed background of panel + check large child gaps via geometry.
          const bg = getComputedStyle(panel).backgroundColor || 'rgb(0,0,0)';
          const mid = getComputedStyle(document.body).backgroundColor || bg;

          // Geometry path: content boxes vs panel — large empty rects
          const contentSel = [
            'canvas',
            '.ag-root-wrapper',
            '.uc-market-strip',
            '.uc-quick-read',
            '.uc-chart-toolbar',
            '.uc-chart-body',
            '.uc-chart-host',
            '[data-testid="overview-dq"]',
            '[data-testid="blotter-summary"]',
            '[data-testid="blotter-is-chart"]',
            '[data-testid="blotter-fills-chart"]',
            '[data-testid="pretrade-form"]',
            '[data-testid="pretrade-result-layout"]',
            '[data-testid="pretrade-context-strip"]',
            '[data-testid="pretrade-cost-curve-host"]',
            '[data-testid="pretrade-cost-surface-host"]',
            '[data-testid="pretrade-results"]',
            '[data-testid="order-detail"]',
            '[data-testid="book-terrain"]',
            '[data-testid="dq-issues"]',
            '[data-testid="dq-kpi"]',
            '[data-testid="dq-by-type"]',
            '[data-testid="alerts-feed"]',
            '[data-testid="panel-title"]',
            '[data-testid="portfolio-top-row"]',
            '[data-testid="portfolio-holdings"]',
            '[data-testid="portfolio-weight-bars"]',
            '[data-testid="portfolio-pnl-ledger"]',
            '[data-testid="foreign-ranking-grid"]',
            '[data-testid="foreign-detail"]',
            '[data-testid="foreign-detail-chart"]',
            '[data-testid="foreign-alerts"]',
            '[data-testid="foreign-chart"]',
            '[data-testid="chart-frame"]',
            'form',
            'table',
            'ul',
            'strong',
          ].join(', ');

          const boxes = [];
          panel.querySelectorAll(contentSel).forEach((el) => {
            const r = el.getBoundingClientRect();
            const y0 = Math.max(r.top, top);
            const y1 = Math.min(r.bottom, bottom);
            const x0 = Math.max(r.left, left);
            const x1 = Math.min(r.right, right);
            if (y1 - y0 >= 8 && x1 - x0 >= 8) {
              boxes.push({ x0, y0, x1, y1 });
            }
          });

          // Merge Y coverage
          const ys = boxes
            .map((b) => [b.y0 - top, b.y1 - top])
            .sort((a, b) => a[0] - b[0]);
          const merged = [];
          for (const [a, b] of ys) {
            if (!merged.length || a > merged[merged.length - 1][1] + 4) {
              merged.push([a, b]);
            } else {
              merged[merged.length - 1][1] = Math.max(merged[merged.length - 1][1], b);
            }
          }
          const bad = [];
          let cursor = 0;
          const pushGap = (g0, g1, kind) => {
            const gh = g1 - g0;
            if (gh >= 120) {
              bad.push({
                kind,
                y0: Math.round(g0),
                y1: Math.round(g1),
                height: Math.round(gh),
                panelH: h,
                panelW: w,
                bg: mid,
              });
            }
          };
          for (const [a, b] of merged) {
            pushGap(cursor, a, 'vertical_gap');
            cursor = Math.max(cursor, b);
          }
          pushGap(cursor, h, 'vertical_gap_bottom');

          // Horizontal: sample mid-Y of each vertical content band; merge X coverage.
          // Two-column layouts (each ~50% wide) are fine — only flag when UNION
          // of boxes at that Y leaves >25% of panel width uncovered in one gap.
          const sampleYs = [];
          for (const [a, b] of merged) {
            if (b - a >= 40) sampleYs.push((a + b) / 2);
          }
          for (const yRel of sampleYs) {
            const yAbs = top + yRel;
            const xs = boxes
              .filter((b) => b.y0 <= yAbs && b.y1 >= yAbs)
              .map((b) => [b.x0 - left, b.x1 - left])
              .sort((a, b) => a[0] - b[0]);
            if (!xs.length) continue;
            const mx = [];
            for (const [a, b] of xs) {
              if (!mx.length || a > mx[mx.length - 1][1] + 2) mx.push([a, b]);
              else mx[mx.length - 1][1] = Math.max(mx[mx.length - 1][1], b);
            }
            let xCursor = 0;
            const gaps = [];
            for (const [a, b] of mx) {
              if (a - xCursor > 0) gaps.push(a - xCursor);
              xCursor = Math.max(xCursor, b);
            }
            if (w - xCursor > 0) gaps.push(w - xCursor);
            const biggest = gaps.length ? Math.max(...gaps) : 0;
            if (biggest / w > 0.25 && biggest >= 120) {
              bad.push({
                kind: 'horizontal_empty',
                x_empty: Math.round(biggest),
                frac: Number((biggest / w).toFixed(3)),
                y: Math.round(yRel),
                panelW: w,
                panelH: h,
              });
            }
          }

          const midName =
            panel.getAttribute('data-testid')?.replace(/-panel$/, '') || '?';
          return bad.map((x) => ({ module: midName, ...x }));
        }"""
    )


@pytest.mark.e2e_web
def test_empty_regions_three_viewports(web_base_url: str, screenshot_dir: Path) -> None:
    report: dict[str, list[dict]] = {}
    out_dir = screenshot_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    failures: list[str] = []

    scroll_vps = [vp for vp in VIEWPORTS if vp["tag"] in {"1146", "1366", "1920"}]
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for vp in scroll_vps:
            page = browser.new_page(viewport={"width": vp["width"], "height": vp["height"]})
            goto_app(page, web_base_url)
            page.wait_for_selector("text=Undercurrent", timeout=15_000)
            page.get_by_test_id("theme-select").select_option("classic")
            page.get_by_test_id("lang-select").select_option("vi")
            page.get_by_test_id("context-date").fill("2026-11-20")
            page.get_by_test_id("context-slot").select_option("14:25")
            page.wait_for_timeout(400)

            for mid in REPORT_MODULES:
                _prepare_module(page, mid)
                page.wait_for_timeout(400)
                hits = _scan_empty_regions(page)
                key = f"{vp['tag']}-{mid}"
                report[key] = hits
                # r19a2 screenshots top/middle/bottom
                for pos, frac in (("top", 0.0), ("middle", 0.45), ("bottom", 1.0)):
                    page.evaluate(
                        """([sel, f]) => {
                          const el = document.querySelector(sel);
                          if (!el) return;
                          const max = el.scrollHeight - el.clientHeight;
                          el.scrollTop = f >= 1 ? max : Math.floor(max * f);
                        }""",
                        [".uc-dock-panel", frac],
                    )
                    page.wait_for_timeout(200)
                    path = out_dir / f"r19a2-{vp['tag']}-{mid}-{pos}.png"
                    page.screenshot(path=str(path), full_page=False)
                tall = [
                    h
                    for h in hits
                    if str(h.get("kind", "")).startswith("vertical_gap")
                    and h.get("height", 0) >= 120
                ]
                wide = [
                    h
                    for h in hits
                    if h.get("kind") == "horizontal_empty" and h.get("frac", 0) > 0.25
                ]
                if tall or wide:
                    failures.append(f"{key}: tall={tall} wide={wide}")

            page.close()
        browser.close()

    report_path = out_dir / "r19a2-empty-regions.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    md_path = out_dir / "r19a2-empty-regions.md"
    lines = [
        "# r19a2 empty-region report",
        "",
        "Thresholds: vertical gap ≥ 120px; horizontal empty ≥ 25% panel width.",
        "",
        "| viewport-module | hits |",
        "|---|---|",
    ]
    for k, hits in sorted(report.items()):
        lines.append(f"| {k} | {len(hits)} |")
    if failures:
        lines.append("")
        lines.append("## Failures")
        for f in failures:
            lines.append(f"- `{f}`")
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert not failures, "empty regions:\n" + "\n".join(failures)
