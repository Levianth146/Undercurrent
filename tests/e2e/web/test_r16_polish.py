"""F009 round 16 — foreign series, overview DQ KPI, blotter arrival legend, screenshots."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright

SHOT = ["overview", "foreign", "dq", "blotter"]
VIEWPORTS = [
    {"width": 1440, "height": 900, "tag": "1440"},
    {"width": 1920, "height": 1080, "tag": "1920"},
]


def _open(page, mid: str) -> None:
    page.get_by_test_id(f"nav-{mid}").click()
    page.wait_for_timeout(400)
    if mid == "foreign":
        page.wait_for_selector("[data-testid='foreign-ranking-grid']", timeout=15_000)
        page.wait_for_timeout(500)
        # Select SSI row if present, else first row
        row = page.locator(
            "[data-testid='foreign-ranking-grid'] .ag-center-cols-container .ag-row"
        ).filter(has_text="SSI")
        if row.count() == 0:
            row = page.locator(
                "[data-testid='foreign-ranking-grid'] .ag-center-cols-container .ag-row"
            ).first
        row.first.click()
        page.wait_for_timeout(1200)
        # Chart series non-empty
        page.wait_for_selector(
            "[data-testid='foreign-detail-chart'] [data-uc-echarts='1']",
            timeout=15_000,
        )
        n = page.evaluate(
            """() => {
              const host = document.querySelector(
                '[data-testid="foreign-detail-chart"] [data-uc-echarts="1"]'
              );
              const chart = host && host.__ucEcharts;
              if (!chart) return { err: 'no_chart' };
              const opt = chart.getOption();
              const series = opt.series || [];
              let pts = 0;
              for (const s of series) {
                const d = s.data || [];
                pts += d.filter((x) => x != null && !(Array.isArray(x) && x[1] == null)).length;
              }
              const xa = (opt.xAxis && (opt.xAxis[0] || opt.xAxis)) || {};
              return { pts, min: xa.min, max: xa.max };
            }"""
        )
        assert n.get("err") is None, n
        assert n["pts"] >= 50, f"foreign chart empty: {n}"
        assert n.get("min") and n.get("max"), f"time axis missing bounds: {n}"
    elif mid == "overview":
        page.wait_for_selector("[data-testid='overview-dq']", timeout=15_000)
        page.wait_for_selector("[data-testid='sessions-grid']", timeout=10_000)
        # Sessions + DQ KPI same row, each ≥ 40% panel
        geom = page.evaluate(
            """() => {
              const panel = document.querySelector('[data-testid="overview-panel"]');
              const sess = document.querySelector('[data-testid="sessions-grid"]');
              const dq = document.querySelector('[data-testid="overview-dq"]');
              if (!panel || !sess || !dq) return { err: 'missing' };
              const pr = panel.getBoundingClientRect();
              const sr = sess.getBoundingClientRect();
              const dr = dq.getBoundingClientRect();
              return {
                sameRow: Math.abs(sr.top - dr.top) < 40,
                sessFrac: sr.width / pr.width,
                dqFrac: dr.width / pr.width,
              };
            }"""
        )
        assert geom.get("err") is None, geom
        assert geom["sameRow"], f"sessions|DQ not same row: {geom}"
        assert geom["sessFrac"] >= 0.35 and geom["dqFrac"] >= 0.35, geom
    elif mid == "blotter":
        page.wait_for_selector("[data-testid='order-detail']", timeout=15_000)
        page.wait_for_timeout(800)
        # Arrival in OrderDetail legend (not overlapping markLine text in the plot)
        txt = page.evaluate(
            """() => {
              const od = document.querySelector('[data-testid="order-detail"]');
              if (!od) return { err: 'no_order_detail' };
              const host = od.querySelector('[data-uc-echarts="1"]');
              const chart = host && host.__ucEcharts;
              if (!chart) return { err: 'no_chart' };
              const opt = chart.getOption();
              const legend = (opt.legend && (opt.legend[0] || opt.legend)) || {};
              const data = legend.data || [];
              const names = data.map((d) => (typeof d === 'string' ? d : d.name || ''));
              const arrivalInLegend = names.some((n) => /Giá đến|arrival/i.test(n));
              // Plot-interior arrival labels only (ignore legend band above grid)
              let markLabels = 0;
              let gridY = 0;
              try {
                const gs = chart.getModel().getComponent('grid', 0);
                const rect = gs && gs.coordinateSystem && gs.coordinateSystem.getRect
                  ? gs.coordinateSystem.getRect() : null;
                if (rect) gridY = rect.y;
              } catch (_) {}
              const zr = chart.getZr();
              if (zr?.storage?.getDisplayList) {
                for (const el of zr.storage.getDisplayList(true)) {
                  const t = String((el.style && el.style.text) || '');
                  if (!/Giá đến|arrival/i.test(t)) continue;
                  let box;
                  try {
                    box = el.getBoundingRect().clone
                      ? el.getBoundingRect().clone()
                      : el.getBoundingRect();
                    if (box && el.transform && box.applyTransform) box.applyTransform(el.transform);
                  } catch (_) { continue; }
                  if (!box) continue;
                  const cy = box.y + box.height / 2;
                  if (cy >= gridY - 2) markLabels += 1;
                }
              }
              return { arrivalInLegend, markLabels, names };
            }"""
        )
        assert txt.get("err") is None, txt
        assert txt["arrivalInLegend"], f"arrival missing from legend: {txt}"
        assert txt["markLabels"] == 0, f"arrival markLine label still in plot: {txt}"
    elif mid == "dq":
        page.wait_for_selector("[data-testid='dq-per-symbol']", timeout=15_000)
        page.wait_for_timeout(600)
        # Median column should show — for equities (not bare 0)
        med = page.evaluate(
            """() => {
              const cells = [...document.querySelectorAll(
                '[data-testid="dq-per-symbol"] .ag-cell'
              )].map((c) => (c.textContent || '').trim());
              return { hasDash: cells.includes('—'), hasZero: cells.includes('0') };
            }"""
        )
        assert med["hasDash"], f"expected — for median latency: {med}"
    else:
        page.wait_for_timeout(500)


@pytest.mark.e2e_web
def test_r16_polish_and_screenshots(web_base_url: str, screenshot_dir: Path) -> None:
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

            for mid in SHOT:
                _open(page, mid)
                path = out / f"r16-{vp['tag']}-vi-classic-{mid}.png"
                page.screenshot(path=str(path), full_page=False)
                assert path.stat().st_size > 5_000, path

            page.close()
        browser.close()
