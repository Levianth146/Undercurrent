"""B3c: one format per column, axes that hold all data, API-sourced method facts, layout."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright
from tests.e2e.web.nav import goto_app, open_module
from tests.e2e.web.test_layout_fill import MODULES, _prepare_module

# Values (series and mark lines) outside the resolved extent of their own axis.
_OUT_OF_AXIS_JS = """() => {
  const out = [];
  let charts = 0;
  for (const el of document.querySelectorAll('[_echarts_instance_]')) {
    const chart = el.__ucEcharts;
    if (!chart || chart.isDisposed()) continue;
    charts += 1;
    const host = el.closest('[data-testid="chart-frame"]');
    const title = host?.querySelector('.uc-chart-toolbar span')?.textContent || '?';
    chart.getModel().eachSeries((series) => {
      const cart = series.coordinateSystem;
      if (!cart || cart.type !== 'cartesian2d') return;
      const data = series.getData();
      for (const dim of ['x', 'y']) {
        const axis = cart.getAxis(dim);
        if (axis.type === 'category') continue;
        const [lo, hi] = axis.scale.getExtent();
        const eps = Math.max(1e-9, (hi - lo) * 1e-6);
        const values = [];
        for (const d of data.mapDimensionsAll(dim)) {
          for (let i = 0; i < data.count(); i += 1) values.push(data.get(d, i));
        }
        for (const mark of (series.option.markLine?.data || [])) {
          if (mark && mark[`${dim}Axis`] != null) values.push(mark[`${dim}Axis`]);
        }
        const bad = values.map(Number).filter(
          (v) => Number.isFinite(v) && (v < lo - eps || v > hi + eps));
        if (bad.length) {
          out.push(`${title} · ${series.name} ${dim}: ${bad.slice(0, 3)} outside [${lo}, ${hi}]`);
        }
      }
    });
  }
  return { charts, out };
}"""


def _console(browser, base: str, width: int = 1146, height: int = 600):
    page = browser.new_page(viewport={"width": width, "height": height})
    goto_app(page, base)
    page.get_by_test_id("lang-select").select_option("vi")
    page.get_by_test_id("context-date").fill("2026-11-19")
    page.get_by_test_id("context-slot").select_option("10:30")
    page.wait_for_timeout(400)
    return page


def _open(page, mid: str) -> None:
    open_module(page, mid)
    _prepare_module(page, mid)
    page.wait_for_timeout(900)


@pytest.mark.e2e_web
def test_every_chart_axis_includes_all_its_data(web_base_url: str) -> None:
    problems: list[str] = []
    seen = 0
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = _console(browser, web_base_url, 1366, 768)
        for mid in MODULES:
            _open(page, mid)
            res = page.evaluate(_OUT_OF_AXIS_JS)
            seen += res["charts"]
            problems += [f"{mid}: {x}" for x in res["out"]]
        browser.close()
    assert seen >= 10, f"only {seen} charts inspected"
    assert not problems, "\n".join(problems)


def _patch(path_fragment: str, change):
    def handler(route) -> None:
        response = route.fetch()
        body = response.json()
        change(body["data"])
        route.fulfill(response=response, body=json.dumps(body))

    return re.compile(path_fragment), handler


@pytest.mark.e2e_web
def test_axes_grow_with_data_beyond_the_limits(web_base_url: str) -> None:
    """Values past the old fixed bounds (weight 40%, notional 50bn) must stay visible."""

    def heavy_weight(data) -> None:
        data["weight_history"][-1]["VIC"] = 0.57

    def large_notional(data) -> None:
        data["points"][-1]["notional_vnd"] = "80000000000"

    problems: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = _console(browser, web_base_url, 1366, 768)
        for pattern, handler in (
            _patch(r"/v1/portfolio/sim_default/analysis", heavy_weight),
            _patch(r"/v1/pretrade/cost-curve", large_notional),
        ):
            page.route(pattern, handler)
        for mid in ("portfolio", "pretrade"):
            _open(page, mid)
            problems += [f"{mid}: {x}" for x in page.evaluate(_OUT_OF_AXIS_JS)["out"]]
        browser.close()
    assert not problems, "\n".join(problems)


@pytest.mark.e2e_web
def test_portfolio_vnd_columns_use_one_format(web_base_url: str) -> None:
    full_vnd = re.compile(r"^-?\d{1,3}(\.\d{3})*$|^0$|^—$")
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = _console(browser, web_base_url)
        _open(page, "portfolio")
        panel = page.get_by_test_id("portfolio-panel")
        for col in ("mtm_vnd", "pnl_vnd", "cash_vnd"):
            cells = panel.locator(f'.ag-cell[col-id="{col}"]')
            cells.first.wait_for(state="attached", timeout=15_000)
            texts = [t.strip() for t in cells.all_inner_texts() if t.strip()]
            assert texts and all(full_vnd.match(t) for t in texts), (col, texts[:6])
            header = panel.locator(f'.ag-header-cell[col-id="{col}"]').first.inner_text()
            assert "VND" in header, (col, header)
        browser.close()


@pytest.mark.e2e_web
def test_batch_chart_visible_with_bucket_labels_and_tidy_summary(web_base_url: str) -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = _console(browser, web_base_url)
        _open(page, "batch")
        frame = page.get_by_test_id("batch-bias-chart")
        frame.locator("canvas").first.wait_for(timeout=15_000)
        box = frame.bounding_box()
        status = page.get_by_test_id("status-bar").bounding_box()
        assert box and status and box["y"] + box["height"] <= status["y"] + 1, (box, status)
        info = frame.locator("[_echarts_instance_]").evaluate(
            """(el) => {
              const chart = el.__ucEcharts;
              const x = chart.getModel().getComponent('xAxis').axis;
              const y = chart.getModel().getComponent('yAxis').axis;
              return {
                shown: x.getViewLabels().map((l) => l.formattedLabel),
                all: chart.getOption().xAxis[0].data,
                yMin: y.scale.getExtent()[0],
              };
            }"""
        )
        assert len(info["all"]) >= 5 and info["shown"] == info["all"], info
        assert info["yMin"] <= -52.5, info
        summary = page.get_by_test_id("batch-conclusion").inner_text().strip()
        assert summary[0].isupper(), summary
        panel = page.get_by_test_id("dock-panel-batch").inner_text()
        spaced = re.findall(r"\d[  ]+%", panel + " ".join(info["all"]))
        assert not spaced, spaced
        browser.close()


@pytest.mark.e2e_web
def test_foreign_top_cusum_lists_never_interleave(web_base_url: str) -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for width, height in ((1146, 600), (1366, 768), (1920, 1080), (768, 1024)):
            page = _console(browser, web_base_url, width, height)
            _open(page, "foreign")
            groups = page.locator('[data-testid="quick-read-stats"] [data-qr-group]')
            assert groups.count() == 2, width
            boxes = []
            for i in range(2):
                group = groups.nth(i)
                head = group.locator(".uc-qr-group-head")
                assert "CUSUM" in head.inner_text()
                items = [
                    item.bounding_box() for item in group.locator(".uc-qr-stat").all()
                ]
                assert items, width
                # one column per list: shared left edge, header above, no item beside another
                assert len({round(b["x"]) for b in items}) == 1, (width, items)
                assert head.bounding_box()["y"] < items[0]["y"], width
                boxes.append(group.bounding_box())
            first, second = boxes
            apart = (
                first["x"] + first["width"] <= second["x"] + 0.5
                or first["y"] + first["height"] <= second["y"] + 0.5
            )
            assert apart, (width, boxes)
            page.close()
        browser.close()


@pytest.mark.e2e_web
def test_method_page_facts_come_from_the_api(web_base_url: str) -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = _console(browser, web_base_url)
        _open(page, "method")
        facts = page.get_by_test_id("method-data-facts")
        facts.locator("li").first.wait_for(timeout=15_000)
        api = page.evaluate(
            """async () => {
              const get = async (u) => (await (await fetch(u)).json()).data;
              return { landing: await get('/v1/landing'), trend: await get('/v1/dq/trend'),
                       examples: await get('/v1/method/examples') };
            }"""
        )
        text = facts.inner_text()
        assert str(api["landing"]["sessions"]["collected"]) in text, text
        frames = [x["frames"] for x in api["trend"]["points"] if x["frames"]]
        for value in (min(frames), max(frames)):
            assert f"{value:,}".replace(",", ".") in text, (value, text)
        if (api["examples"]["book_pull"] or {}).get("symbol") == "SSI":
            examples = page.get_by_test_id("method-examples").inner_text()
            assert "B — Mã SSI (CTCP Chứng khoán SSI)" in examples, examples
        browser.close()


@pytest.mark.e2e_web
def test_pipeline_hashes_and_finished_column(web_base_url: str) -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = _console(browser, web_base_url)
        _open(page, "pipeline")
        grid = page.get_by_test_id("pipeline-stage-grid")
        code = grid.locator('.ag-cell[col-id="input_fingerprint"] code')
        code.first.wait_for(timeout=15_000)
        assert "sha256:" not in page.get_by_test_id("pipeline-panel").inner_text()
        assert all(re.fullmatch(r"[0-9a-f]{10}", t) for t in code.all_inner_texts())
        # No dead gap: "Xong" sits over its values, right after the hash column.
        head = grid.locator('.ag-header-cell[col-id="finished_at"] .ag-header-cell-text')
        cell = grid.locator('.ag-cell[col-id="finished_at"]').first
        hash_cell = grid.locator('.ag-cell[col-id="input_fingerprint"]').first
        text_left = cell.evaluate(
            "(el) => el.getBoundingClientRect().left "
            "+ parseFloat(getComputedStyle(el).paddingLeft)"
        )
        assert abs(head.bounding_box()["x"] - text_left) <= 4
        used = hash_cell.evaluate(
            "(el) => el.querySelector('button').getBoundingClientRect().right "
            "- el.getBoundingClientRect().left"
        )
        assert hash_cell.bounding_box()["width"] - used <= 32
        browser.close()


# Disclaimer: whole text on screen; no status item cut off or overlapping.
_STATUS_FIT_JS = """() => {
  const bar = document.querySelector('[data-testid="status-bar"]');
  const out = [];
  const note = bar.querySelector('[data-testid="status-disclaimer"]');
  const nr = note.getBoundingClientRect();
  if (note.scrollWidth > note.clientWidth + 1 || note.scrollHeight > note.clientHeight + 1) {
    out.push(`disclaimer cut: ${note.scrollWidth}/${note.clientWidth}`);
  }
  if (nr.right > innerWidth + 0.5 || nr.bottom > innerHeight + 0.5 || nr.left < 0) {
    out.push('disclaimer off screen');
  }
  for (const el of bar.querySelectorAll('.uc-status-chip, .uc-status-clock')) {
    const r = el.getBoundingClientRect();
    const box = el.parentElement.getBoundingClientRect();
    if (r.left < box.left - 0.5 || r.right > box.right + 0.5 || r.right > innerWidth) {
      out.push(`clipped: ${el.textContent}`);
    }
    if (r.right > nr.left + 0.5 && r.left < nr.right - 0.5
        && r.bottom > nr.top + 0.5 && r.top < nr.bottom - 0.5) {
      out.push(`overlaps disclaimer: ${el.textContent}`);
    }
  }
  if (bar.getBoundingClientRect().bottom > innerHeight + 0.5) out.push('bar off screen');
  return out;
}"""


@pytest.mark.e2e_web
def test_status_bar_disclaimer_fully_readable_and_screenshots(
    web_base_url: str, screenshot_dir: Path
) -> None:
    problems: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch(ignore_default_args=["--hide-scrollbars"])
        for width, height in ((1146, 600), (1366, 768), (768, 1024)):
            page = _console(browser, web_base_url, width, height)
            page.wait_for_timeout(1200)
            for lang in ("vi", "en"):
                page.get_by_test_id("lang-select").select_option(lang)
                page.wait_for_timeout(400)
                problems += [f"{width} {lang}: {x}" for x in page.evaluate(_STATUS_FIT_JS)]
            page.close()
        page = _console(browser, web_base_url)
        for theme, tag in (("desk", "toi"), ("classic", "sang")):
            page.get_by_test_id("theme-select").select_option(theme)
            for mid in ("portfolio", "batch", "foreign", "method", "pipeline"):
                _open(page, mid)
                page.screenshot(path=str(screenshot_dir / f"b3c-{tag}-{mid}-1146.png"))
        browser.close()
    assert not problems, "\n".join(dict.fromkeys(problems))
