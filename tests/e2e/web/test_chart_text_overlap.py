"""F009 round 14 — ECharts text bbox vs plot rect; section width ≥90% or sibling."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright
from tests.e2e.web.nav import goto_app, open_module

MODULES_WITH_CHARTS = [
    "overview",
    "foreign",
    "book",
    "dq",
    "pretrade",
    "blotter",
    "portfolio",
]


_CHART_TEXT_AUDIT_JS = """() => {
  const out = [];
  const hosts = document.querySelectorAll('[data-uc-echarts="1"]');
  for (const host of hosts) {
    const chart = host.__ucEcharts;
    if (!chart || typeof chart.getModel !== 'function') continue;
    const title = (host.closest('[data-testid="chart-frame"]')
      ?.querySelector('.uc-chart-toolbar span')?.textContent || '?').slice(0, 48);
    let gridRect;
    try {
      const grid = chart.getModel().getComponent('grid', 0);
      if (!grid) continue;
      const coord = chart.getModel().getComponent
        ? chart.convertToPixel
        : null;
      // Prefer coordinate system rect
      const gs = chart.getModel().getComponent('grid', 0);
      const rect = gs && gs.coordinateSystem && gs.coordinateSystem.getRect
        ? gs.coordinateSystem.getRect()
        : null;
      if (rect) {
        gridRect = { x: rect.x, y: rect.y, w: rect.width, h: rect.height };
      }
    } catch (e) {
      out.push({ title, err: String(e) });
      continue;
    }
    if (!gridRect || gridRect.w < 20 || gridRect.h < 20) continue;

    const zr = chart.getZr();
    const storage = zr && zr.storage;
    if (!storage || typeof storage.getDisplayList !== 'function') continue;
    const texts = [];
    const hostRect = host.getBoundingClientRect();
    for (const el of storage.getDisplayList(true)) {
      if (!el || el.ignore) continue;
      const t = el.type || (el.style && el.style.text != null ? 'text' : '');
      const isText = t === 'text' || (el.style && el.style.text != null && el.style.text !== '');
      if (!isText) continue;
      let box;
      try {
        if (el.getBoundingRect) {
          box = el.getBoundingRect().clone
            ? el.getBoundingRect().clone()
            : el.getBoundingRect();
          // Apply zrender local→world transform when present
          if (box && el.transform && typeof box.applyTransform === 'function') {
            box.applyTransform(el.transform);
          } else if (el.getTransformedBoundingRect) {
            box = el.getTransformedBoundingRect();
          }
        }
      } catch (_) { continue; }
      if (!box) continue;
      const x = box.x, y = box.y, w = box.width, h = box.height;
      if (w < 2 || h < 2) continue;
      const label = String((el.style && el.style.text) || '').slice(0, 32);
      texts.push({ x, y, w, h, label });
    }

    // Clip vs host canvas: axis names may sit a few px past the edge — pad 10
    const pad = 10;
    for (const tx of texts) {
      const left = tx.x;
      const right = tx.x + tx.w;
      const top = tx.y;
      const bottom = tx.y + tx.h;
      const outside =
        right < -pad ||
        left > hostRect.width + pad ||
        bottom < -pad ||
        top > hostRect.height + pad;
      if (outside) {
        out.push({
          title,
          reason: 'clipped',
          label: tx.label,
          text: { x: Math.round(tx.x), y: Math.round(tx.y), w: Math.round(tx.w) },
          host: { w: Math.round(hostRect.width), h: Math.round(hostRect.height) },
        });
      }
    }

    // Arrival markLine labels must sit in the right gutter (not over the plot).
    // Skip legend band (top of chart, above grid) — legend may carry "Giá đến …".
    const arrivalRe = /(arrival|Giá đến)/i;
    for (const tx of texts) {
      if (!arrivalRe.test(tx.label || '')) continue;
      const cx = tx.x + tx.w / 2;
      const cy = tx.y + tx.h / 2;
      if (cy < gridRect.y - 2) continue; // legend / toolbar
      const gutterStart = gridRect.x + gridRect.w * 0.92;
      if (cx < gutterStart) {
        out.push({
          title,
          reason: 'markline_over_series',
          label: tx.label,
          cx: Math.round(cx),
          cy: Math.round(cy),
          gutterStart: Math.round(gutterStart),
        });
      }
    }

    // All text vs all other text (legend × axis name, markLine × series labels)
    for (let i = 0; i < texts.length; i++) {
      for (let j = i + 1; j < texts.length; j++) {
        const a = texts[i], b = texts[j];
        if (a.label && a.label === b.label) continue;
        const ox = Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x);
        const oy = Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y);
        // Severe: substantial area overlap (not just adjacent ticks sharing an edge)
        if (ox > 12 && oy > 10) {
          out.push({
            title,
            reason: 'text_overlap',
            a: a.label,
            b: b.label,
            ox: Math.round(ox),
            oy: Math.round(oy),
          });
        }
      }
    }
  }
  return out;
}"""


# Full-width AG grids named in round 15 (measure .ag-root-wrapper, not flex shell)
_FULLWIDTH_GRID_TESTIDS = (
    "foreign-ranking-grid",
    "book-events",
    "book-ranking",
    "dq-per-symbol",
)

_SECTION_WIDTH_JS = """(fullIds) => {
  const out = [];
  const panels = document.querySelectorAll('[data-testid$="-panel"]');
  for (const panel of panels) {
    const pr = panel.getBoundingClientRect();
    if (pr.width < 200) continue;
    // Required full-width grids: AG root vs panel
    for (const id of fullIds) {
      const host = panel.querySelector('[data-testid=\"' + id + '\"]');
      if (!host) continue;
      const root = host.querySelector('.ag-root-wrapper') || host;
      const r = root.getBoundingClientRect();
      if (r.height < 40 || r.width < 40) continue;
      const frac = r.width / pr.width;
      if (frac < 0.90) {
        out.push({
          panel: panel.getAttribute('data-testid'),
          section: id,
          frac: Math.round(frac * 1000) / 1000,
          w: Math.round(r.width),
          panelW: Math.round(pr.width),
          kind: 'ag-grid',
        });
      }
    }
    // Other data-uc-section rows: ≥90% or paired sibling
    const sections = [...panel.querySelectorAll('[data-uc-section]')];
    const rows = [];
    for (const el of sections) {
      const r = el.getBoundingClientRect();
      if (r.height < 8 || r.width < 8) continue;
      let row = rows.find((x) => Math.abs(x.top - r.top) < 12);
      if (!row) {
        row = { top: r.top, items: [] };
        rows.push(row);
      }
      row.items.push({
        name: el.getAttribute('data-uc-section') || '?',
        w: r.width,
        left: r.left,
      });
    }
    for (const row of rows) {
      if (row.items.length >= 2) continue;
      const alone = row.items[0];
      if (!alone) continue;
      const frac = alone.w / pr.width;
      if (frac < 0.90) {
        out.push({
          panel: panel.getAttribute('data-testid'),
          section: alone.name,
          frac: Math.round(frac * 1000) / 1000,
          w: Math.round(alone.w),
          panelW: Math.round(pr.width),
        });
      }
    }
  }
  return out;
}"""


def _prepare(page, mid: str) -> None:
    open_module(page, mid)
    page.wait_for_timeout(400)
    if mid == "overview":
        page.wait_for_selector("[data-testid='overview-panel']", timeout=15_000)
    elif mid == "dq":
        page.wait_for_selector("[data-testid='dq-kpi']", timeout=15_000)
    elif mid == "blotter":
        page.wait_for_selector("[data-testid='blotter-panel']", timeout=15_000)
        page.wait_for_timeout(600)
    elif mid == "pretrade":
        page.wait_for_selector("[data-testid='pretrade-panel']", timeout=15_000)
        # Trigger a calc if idle so cost curve mounts
        btn = page.query_selector("[data-testid='pretrade-run']")
        if btn:
            btn.click()
            page.wait_for_timeout(800)
    else:
        page.wait_for_selector(f"[data-testid='{mid}-panel']", timeout=15_000)
    page.wait_for_timeout(700)


@pytest.mark.e2e_web
def test_chart_text_and_section_width(web_base_url: str, screenshot_dir: Path) -> None:
    out = screenshot_dir
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        goto_app(page, web_base_url)
        page.wait_for_selector("text=Undercurrent", timeout=15_000)
        page.get_by_test_id("theme-select").select_option("classic")
        page.get_by_test_id("lang-select").select_option("vi")
        page.get_by_test_id("context-date").fill("2026-11-19")
        page.get_by_test_id("context-slot").select_option("10:30")

        all_clip: list = []
        all_width: list = []
        for mid in MODULES_WITH_CHARTS:
            _prepare(page, mid)
            clip = page.evaluate(_CHART_TEXT_AUDIT_JS)
            # Filter soft overlaps (same-axis adjacent ticks) — keep clipped + severe
            severe = []
            for c in clip:
                if c.get("reason") in ("clipped", "markline_over_series"):
                    severe.append(c)
                elif (
                    c.get("reason") == "text_overlap"
                    and c.get("ox", 0) > 20
                    and c.get("oy", 0) > 8
                ):
                    severe.append(c)
            for c in severe:
                c["module"] = mid
            all_clip.extend(severe)
            width = page.evaluate(
                _SECTION_WIDTH_JS, list(_FULLWIDTH_GRID_TESTIDS)
            )
            for w in width:
                w["module"] = mid
            all_width.extend(width)

            # DQ KPI paired row smoke
            if mid == "dq":
                pair = page.evaluate(
                    """() => {
                      const a = document.querySelector('[data-testid="dq-issues"]');
                      const b = document.querySelector('[data-testid="dq-kpi"]');
                      if (!a || !b) return { err: 'missing' };
                      const ra = a.getBoundingClientRect(), rb = b.getBoundingClientRect();
                      return {
                        sameRow: Math.abs(ra.top - rb.top) < 20,
                        hDiff: Math.abs(ra.height - rb.height),
                      };
                    }"""
                )
                assert pair.get("err") is None, pair
                assert pair["sameRow"], f"DQ issues|KPI not same row: {pair}"

            assert page.get_by_test_id("menu-bar").is_visible()

        assert not all_clip, f"chart text clip/overlap: {all_clip[:12]}"
        assert not all_width, f"one-sided dead space (width < 90%): {all_width}"

        # One reference screenshot of nav + DQ
        _prepare(page, "dq")
        page.screenshot(path=str(out / "r14-chart-audit-dq-1440.png"), full_page=False)
        browser.close()


# Partial truncation: any text box crossing a canvas edge by more than 1 px. The audit
# above only reports text that is entirely outside, so a half-cut axis title passed it.
_TRUNCATED_TEXT_JS = """(rootTestId) => {
  const root = document.querySelector(`[data-testid="${rootTestId}"]`);
  const out = [];
  const seen = [];
  for (const host of (root ? root.querySelectorAll('[data-uc-echarts="1"]') : [])) {
    const chart = host.__ucEcharts;
    if (!chart || chart.isDisposed()) continue;
    const width = chart.getWidth();
    const height = chart.getHeight();
    for (const el of chart.getZr().storage.getDisplayList(true)) {
      const label = el && el.style && el.style.text;
      if (!label || el.ignore || el.invisible) continue;
      const box = el.getBoundingRect().clone();
      if (el.transform) box.applyTransform(el.transform);
      if (box.width < 2 || box.height < 2) continue;
      seen.push(String(label));
      const over = Math.max(
        -box.x, -box.y, box.x + box.width - width, box.y + box.height - height,
      );
      if (over > 1) out.push({ label: String(label).slice(0, 40), overPx: Math.round(over) });
    }
  }
  return { truncated: out, seen };
}"""

# Axis titles of the cost surface (i18n keys pretrade.axisNotionalTy / pretrade.axisTod).
_SURFACE_AXIS_KEYS = ("pretrade.axisNotionalTy", "pretrade.axisTod")


@pytest.mark.e2e_web
@pytest.mark.parametrize(
    "size",
    [{"width": 1146, "height": 600}, {"width": 1920, "height": 1080}],
    ids=lambda s: str(s["width"]),
)
@pytest.mark.parametrize("lang", ["vi", "en"])
def test_cost_surface_text_not_truncated(
    web_base_url: str, screenshot_dir: Path, size: dict[str, int], lang: str
) -> None:
    catalog = json.loads(
        (Path(__file__).parents[3] / "web" / "src" / "i18n" / f"{lang}.json").read_text()
    )
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport=size)
        goto_app(page, web_base_url, "/app/front/pretrade")
        page.get_by_test_id("lang-select").select_option(lang)
        page.get_by_test_id("context-date").fill("2026-11-19")
        page.get_by_test_id("context-slot").select_option("10:30")
        surface = page.get_by_test_id("pretrade-cost-surface")
        page.wait_for_selector("[data-testid='pretrade-cost-surface'] canvas", timeout=30_000)
        page.wait_for_load_state("networkidle")
        surface.scroll_into_view_if_needed()
        page.wait_for_timeout(800)
        audit = page.evaluate(_TRUNCATED_TEXT_JS, "pretrade-cost-surface")
        surface.screenshot(path=str(screenshot_dir / f"surface-{lang}-{size['width']}.png"))
        browser.close()
    for key in _SURFACE_AXIS_KEYS:
        assert catalog[key] in audit["seen"], f"axis title not drawn: {catalog[key]!r}"
    assert audit["truncated"] == []
