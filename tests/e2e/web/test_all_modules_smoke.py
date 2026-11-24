"""E2E matrix: all modules in vi+Classic and en+Desk; screenshots under report/figures/web/."""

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


def _assert_no_clipped_headers(page) -> None:
    """Fail if any visible AG Grid header label is wider than its cell (ellipsis/clip).

    Measures rendered text width via Range vs the header-cell content box — catches
    cases where scrollWidth===clientWidth due to overflow:hidden + ellipsis.
    """
    clipped = page.evaluate(
        """() => {
          const out = [];
          const cells = document.querySelectorAll('.ag-header-cell');
          for (const cell of cells) {
            const rect = cell.getBoundingClientRect();
            // Include scrolled-off columns (width still set); skip only display:none
            if (rect.width < 2 && cell.offsetWidth < 2) continue;
            const cellW = Math.max(rect.width, cell.offsetWidth || 0);
            if (cellW < 2) continue;
            const label =
              cell.querySelector('.ag-header-cell-text') ||
              cell.querySelector('.ag-header-cell-label');
            if (!label) continue;
            const t = (label.textContent || '').replace(/\\s+/g, ' ').trim();
            if (!t) continue;
            // Prefer offsetWidth for scrolled-off cells (getBoundingClientRect can be 0)
            const range = document.createRange();
            range.selectNodeContents(label);
            const tr = range.getBoundingClientRect();
            const textW = Math.max(tr.width, label.scrollWidth || 0);
            const style = getComputedStyle(cell);
            const pad =
              (parseFloat(style.paddingLeft) || 0) + (parseFloat(style.paddingRight) || 0);
            const avail = cellW - pad;
            if (textW > avail + 1.5) {
              out.push({ text: t, textW: Math.round(textW), avail: Math.round(avail) });
            }
          }
          return out;
        }"""
    )
    assert not clipped, f"clipped AG Grid headers at 1440px: {clipped}"


def _assert_overview_dq_kpi(page) -> None:
    """Overview DQ KPI block sits beside sessions (not a wrapping one-liner)."""
    info = page.evaluate(
        """() => {
          const el = document.querySelector('[data-testid="overview-dq"]');
          const sess = document.querySelector('[data-testid="sessions-grid"]');
          if (!el) return { err: 'missing' };
          const text = (el.textContent || '').trim();
          const er = el.getBoundingClientRect();
          const sr = sess ? sess.getBoundingClientRect() : null;
          return {
            text,
            hasKpi: /p50|p95|p99/i.test(text),
            hasFrames: /khung|frames/i.test(text),
            sameRow: sr ? Math.abs(sr.top - er.top) < 48 : false,
            w: Math.round(er.width),
          };
        }"""
    )
    assert info.get("err") is None, f"overview DQ missing: {info}"
    assert info.get("hasKpi") and info.get("hasFrames"), f"DQ KPI incomplete: {info}"
    assert info.get("sameRow"), f"DQ KPI not beside sessions: {info}"
    assert info.get("w", 0) >= 280, f"DQ KPI too narrow: {info}"


@pytest.mark.e2e_web
def test_all_modules_vi_classic_and_en_desk(web_base_url: str, screenshot_dir: Path) -> None:
    out = screenshot_dir
    paths: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.goto(web_base_url, wait_until="load", timeout=60_000)
        page.wait_for_selector("text=Undercurrent", timeout=15_000)

        page.get_by_test_id("theme-select").select_option("classic")
        page.get_by_test_id("lang-select").select_option("vi")
        page.wait_for_timeout(400)

        page.get_by_test_id("context-date").fill("2026-11-19")
        page.get_by_test_id("context-slot").select_option("10:30")

        for mid in MODULES:
            page.get_by_test_id(f"nav-{mid}").click()
            if mid == "overview":
                page.wait_for_selector("[data-testid='overview-dq']", timeout=15_000)
                page.wait_for_timeout(800)
                _assert_no_clipped_headers(page)
                _assert_overview_dq_kpi(page)
            elif mid == "foreign":
                page.wait_for_selector("[data-testid='foreign-ranking-grid']", timeout=15_000)
                page.wait_for_timeout(600)
                _assert_no_clipped_headers(page)
            elif mid == "book":
                page.wait_for_selector("[data-testid='book-ranking']", timeout=15_000)
                page.wait_for_timeout(500)
                first_evt = page.locator(
                    "[data-testid='book-events'] .ag-center-cols-container .ag-row"
                ).first
                if first_evt.count():
                    first_evt.click()
                    page.wait_for_timeout(900)
                _assert_no_clipped_headers(page)
            elif mid == "portfolio":
                page.wait_for_selector("[data-testid='portfolio-panel']", timeout=15_000)
                page.wait_for_timeout(800)
                _assert_no_clipped_headers(page)
            elif mid == "dq":
                page.wait_for_selector("[data-testid='dq-panel']", timeout=15_000)
                page.wait_for_timeout(800)
            elif mid == "pretrade":
                page.wait_for_selector("[data-testid='pretrade-result-layout']", timeout=20_000)
                page.wait_for_timeout(600)
            else:
                page.wait_for_timeout(600)
            path = out / f"vi-classic-{mid}.png"
            page.screenshot(path=str(path), full_page=False)
            paths.append(str(path))

        page.get_by_test_id("theme-select").select_option("desk")
        page.get_by_test_id("lang-select").select_option("en")
        page.wait_for_timeout(500)

        for mid in MODULES:
            page.get_by_test_id(f"nav-{mid}").click()
            page.wait_for_timeout(600)
            path = out / f"en-desk-{mid}.png"
            page.screenshot(path=str(path), full_page=False)
            paths.append(str(path))

        browser.close()

    assert len(paths) == len(MODULES) * 2
    missing = [p for p in paths if not Path(p).is_file() or Path(p).stat().st_size < 1000]
    assert not missing, f"missing/empty screenshots: {missing}"
    print("SCREENSHOTS:")
    for p in paths:
        print(p)
