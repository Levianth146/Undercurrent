"""F009 round 12 — blotter + DQ screenshots at 1440 and 1920."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright

VIEWPORTS = [
    {"width": 1440, "height": 900, "tag": "1440"},
    {"width": 1920, "height": 1080, "tag": "1920"},
]


@pytest.mark.e2e_web
def test_blotter_and_dq_screenshots(web_base_url: str, screenshot_dir: Path) -> None:
    out = screenshot_dir
    paths: list[str] = []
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

            page.get_by_test_id("nav-blotter").click()
            page.wait_for_selector("[data-testid='blotter-panel']", timeout=15_000)
            page.wait_for_selector("[data-testid='order-detail']", timeout=15_000)
            page.wait_for_selector("[data-testid='blotter-is-chart']", timeout=10_000)
            page.wait_for_timeout(1000)
            # IS chart must stay in its box (not overlap order-detail)
            geom = page.evaluate(
                """() => {
                  const isc = document.querySelector('[data-testid="blotter-is-chart"]');
                  const od = document.querySelector('[data-testid="order-detail"]');
                  if (!isc || !od) return { err: 'missing' };
                  const a = isc.getBoundingClientRect();
                  const b = od.getBoundingClientRect();
                  return {
                    overlap: a.bottom > b.top + 2 && a.top < b.bottom - 2,
                    isH: Math.round(a.height),
                    odH: Math.round(b.height),
                    isBottom: Math.round(a.bottom),
                    odTop: Math.round(b.top),
                  };
                }"""
            )
            assert geom.get("err") is None, geom
            assert not geom["overlap"], f"IS chart overlaps OrderDetail: {geom}"
            assert geom["isH"] <= 270, f"IS row taller than 260px: {geom}"
            assert geom["odH"] >= 280, f"OrderDetail fills chart too short: {geom}"
            # Open-loop note translated (no English square-root in vi caveat)
            qr = page.get_by_test_id("quick-read")
            txt = qr.inner_text()
            assert "open-loop" in txt.lower() or "Open-loop" in txt or "tác động vĩnh viễn" in txt
            assert "square-root forecast" not in txt

            p_blot = out / f"fill-{vp['tag']}-blotter.png"
            page.screenshot(path=str(p_blot), full_page=False)
            paths.append(str(p_blot))

            page.get_by_test_id("nav-dq").click()
            page.wait_for_selector("[data-testid='dq-panel']", timeout=15_000)
            page.wait_for_selector("[data-testid='dq-frames-per-min']", timeout=10_000)
            page.wait_for_timeout(800)
            fpm_h = page.evaluate(
                """() => {
                  const el = document.querySelector('[data-testid="dq-frames-per-min"]');
                  return el ? Math.round(el.getBoundingClientRect().height) : 0;
                }"""
            )
            assert fpm_h >= 220, f"frames/min chart height {fpm_h} < 220"
            # hist/fpm row must not intersect trend
            ov = page.evaluate(
                """() => {
                  const a = document.querySelector('[data-uc-section="dq-hist-fpm"]');
                  const b = document.querySelector('[data-uc-section="dq-trend"]');
                  if (!a || !b) return { err: 'missing' };
                  const ra = a.getBoundingClientRect(), rb = b.getBoundingClientRect();
                  return {
                    overlap: ra.bottom > rb.top + 1 && ra.top < rb.bottom - 1,
                    aBottom: Math.round(ra.bottom),
                    bTop: Math.round(rb.top),
                  };
                }"""
            )
            assert ov.get("err") is None, ov
            assert not ov["overlap"], f"DQ frames/min overlaps trend: {ov}"
            p_dq = out / f"fill-{vp['tag']}-dq.png"
            page.screenshot(path=str(p_dq), full_page=False)
            paths.append(str(p_dq))

            page.close()
        browser.close()

    assert len(paths) == 4
    for p in paths:
        assert Path(p).is_file() and Path(p).stat().st_size > 1000, p
    print("SCREENSHOTS:")
    for p in paths:
        print(p)
