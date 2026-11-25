"""F009 round 19a3 — tooltips at edges, pretrade filled, screenshots 3 VPs × scroll."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright
from tests.e2e.web.nav import goto_app
from tests.e2e.web.test_layout_fill import FILL_MODULES, MODULES, _prepare_module

VPS = [
    {"width": 1430, "height": 650, "tag": "1430"},
    {"width": 1366, "height": 768, "tag": "1366"},
    {"width": 1920, "height": 1080, "tag": "1920"},
]


def _scroll_end(page) -> None:
    page.evaluate(
        """() => {
          const host = document.querySelector('.uc-dock-panel');
          if (host) host.scrollTop = host.scrollHeight;
        }"""
    )
    page.wait_for_timeout(200)


def _scroll_frac(page, frac: float) -> None:
    page.evaluate(
        """(frac) => {
          const host = document.querySelector('.uc-dock-panel');
          if (!host) return;
          const max = Math.max(0, host.scrollHeight - host.clientHeight);
          host.scrollTop = Math.round(max * frac);
        }""",
        frac,
    )
    page.wait_for_timeout(150)


def _assert_tooltip_not_clipped(page, *, mid: str) -> None:
    """Hover top-right of first chart canvas; tooltip (if any) must stay in viewport."""
    info = page.evaluate(
        """() => {
          const canvas = document.querySelector(
            '[data-testid="book-terrain"] canvas, [data-testid="chart-frame"] canvas, canvas'
          );
          if (!canvas) return { ok: true, reason: 'no_canvas' };
          const r = canvas.getBoundingClientRect();
          return {
            ok: true,
            x: Math.min(r.right - 12, r.left + r.width * 0.85),
            y: Math.min(r.top + 18, r.bottom - 8),
            vw: window.innerWidth,
            vh: window.innerHeight,
          };
        }"""
    )
    if not info.get("x"):
        return
    page.mouse.move(float(info["x"]), float(info["y"]))
    page.wait_for_timeout(400)
    clip = page.evaluate(
        """() => {
          const tips = [...document.querySelectorAll(
            'div[style*="position: absolute"], .echarts-tooltip, div[class*="tooltip"]'
          )].filter((el) => {
            const r = el.getBoundingClientRect();
            const txt = (el.textContent || '').trim();
            return txt.length > 2 && r.width > 20 && r.height > 10 && r.bottom > 0;
          });
          if (!tips.length) return null; // no tooltip is fine (empty series)
          const bad = [];
          for (const el of tips) {
            const r = el.getBoundingClientRect();
            if (r.top < -2 || r.left < -2 || r.right > window.innerWidth + 2
                || r.bottom > window.innerHeight + 2) {
              bad.push({
                t: Math.round(r.top), l: Math.round(r.left),
                r: Math.round(r.right), b: Math.round(r.bottom),
                txt: (el.textContent || '').slice(0, 40),
              });
            }
          }
          return bad.length ? bad : null;
        }"""
    )
    assert not clip, f"tooltip clipped [{mid}]: {clip}"


@pytest.mark.e2e_web
def test_r19a3_screenshots_and_tooltips(web_base_url: str, screenshot_dir: Path) -> None:
    out = screenshot_dir
    paths: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for vp in VPS:
            page = browser.new_page(
                viewport={"width": int(vp["width"]), "height": int(vp["height"])}
            )
            goto_app(page, web_base_url)
            page.wait_for_selector("text=Undercurrent", timeout=15_000)
            page.get_by_test_id("theme-select").select_option("classic")
            page.get_by_test_id("lang-select").select_option("vi")
            page.get_by_test_id("context-date").fill("2026-11-20")
            page.get_by_test_id("context-slot").select_option("14:25")
            page.wait_for_timeout(400)

            for mid in MODULES:
                if mid not in FILL_MODULES and mid not in ("batch", "method"):
                    continue
                _prepare_module(page, mid)
                if mid == "book":
                    page.wait_for_timeout(900)
                    _assert_tooltip_not_clipped(page, mid=mid)
                if mid == "pretrade":
                    page.wait_for_selector(
                        "[data-testid='pretrade-result-layout']", timeout=20_000
                    )
                    # Must not stay idle-empty
                    assert page.get_by_test_id("pretrade-context-strip").count()
                    empty = page.locator("[data-testid='pretrade-idle']")
                    assert empty.count() == 0
                if mid == "method" and int(vp["width"]) >= 1600:
                    page.wait_for_timeout(400)
                    assert page.get_by_test_id("method-highlight-rail").count() >= 1

                for pos, frac in (("top", 0.0), ("middle", 0.5), ("bottom", 1.0)):
                    if pos == "bottom":
                        _scroll_end(page)
                    else:
                        _scroll_frac(page, frac)
                    path = out / f"r19a3-{vp['tag']}-{mid}-{pos}.png"
                    page.screenshot(path=str(path), full_page=False)
                    paths.append(str(path))

            page.close()
        browser.close()

    assert paths
    missing = [p for p in paths if not Path(p).is_file() or Path(p).stat().st_size < 1000]
    assert not missing, f"missing screenshots: {missing}"
    print("SCREENSHOTS:")
    for p in paths:
        print(p)
