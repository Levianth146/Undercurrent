"""F009 round 18 — scroll each module; last section above status; no overlap at 3 positions."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright
from tests.e2e.web.test_layout_fill import (
    FILL_MODULES,
    MODULES,
    _assert_no_section_overlap,
    _prepare_module,
)

SCROLL_VPS = [
    {"width": 1430, "height": 650, "tag": "1430"},
    {"width": 1366, "height": 768, "tag": "1366"},
]


def _scroll_host(page):
    return page.evaluate(
        """() => {
          const stack = document.querySelector('.uc-dock-panel > .uc-panel-stack')
            || document.querySelector('.uc-panel-stack');
          return stack || null;
        }"""
    )


def _set_scroll(page, *, frac: float) -> None:
    page.evaluate(
        """(frac) => {
          const stack = document.querySelector('.uc-dock-panel > .uc-panel-stack')
            || document.querySelector('.uc-panel-stack');
          if (!stack) return;
          const max = Math.max(0, stack.scrollHeight - stack.clientHeight);
          stack.scrollTop = Math.round(max * frac);
        }""",
        frac,
    )
    page.wait_for_timeout(200)


def _assert_last_section_above_status(page, *, mid: str, pos: str) -> None:
    bad = page.evaluate(
        """() => {
          const status = document.querySelector('[data-testid="status-bar"]');
          const statusTop = status
            ? status.getBoundingClientRect().top
            : window.innerHeight;
          const panel = document.querySelector('[data-testid$="-panel"]')
            || document.querySelector('[data-testid="overview-panel"]');
          if (!panel) return { reason: 'no_panel' };
          const stack = panel.classList.contains('uc-panel-stack')
            ? panel
            : panel.querySelector('.uc-panel-stack') || panel;
          // Last *stack child* with real height (not nested data-uc-section only)
          const children = [...stack.children].filter((el) => {
            const r = el.getBoundingClientRect();
            return r.height >= 8 && r.width >= 8;
          });
          if (!children.length) return { reason: 'no_sections' };
          const last = children[children.length - 1];
          const r = last.getBoundingClientRect();
          const name = last.getAttribute('data-uc-section')
            || last.getAttribute('data-testid')
            || last.className?.toString?.().slice(0, 40)
            || last.tagName;
          // Bottom of content must not sit under the status bar
          if (r.bottom > statusTop + 2) {
            return {
              reason: 'under_status',
              name,
              bottom: Math.round(r.bottom),
              statusTop: Math.round(statusTop),
            };
          }
          // At scroll-bottom the last child should intersect the viewport above status
          const intersects = r.bottom > 48 && r.top < statusTop - 4;
          if (!intersects) {
            return {
              reason: 'not_visible',
              name,
              top: Math.round(r.top),
              bottom: Math.round(r.bottom),
              statusTop: Math.round(statusTop),
            };
          }
          return null;
        }"""
    )
    assert not bad, f"last section vs status [{mid}/{pos}]: {bad}"


@pytest.mark.e2e_web
def test_scroll_positions_no_overlap(web_base_url: str, screenshot_dir: Path) -> None:
    out = screenshot_dir
    paths: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for vp in SCROLL_VPS:
            page = browser.new_page(
                viewport={"width": int(vp["width"]), "height": int(vp["height"])}
            )
            page.goto(web_base_url, wait_until="load", timeout=60_000)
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
                    page.wait_for_timeout(800)
                for pos, frac in (("top", 0.0), ("middle", 0.5), ("bottom", 1.0)):
                    _set_scroll(page, frac=frac)
                    if mid in FILL_MODULES:
                        _assert_no_section_overlap(page, mid=f"{mid}:{pos}")
                    if pos == "bottom" and mid in FILL_MODULES:
                        _assert_last_section_above_status(page, mid=mid, pos=pos)
                    path = out / f"scroll-{vp['tag']}-{mid}-{pos}.png"
                    page.screenshot(path=str(path), full_page=False)
                    paths.append(str(path))

            page.close()
        browser.close()

    assert paths, "expected screenshots"
    missing = [
        p for p in paths if not Path(p).is_file() or Path(p).stat().st_size < 1000
    ]
    assert not missing, f"missing/empty screenshots: {missing}"
    print("SCREENSHOTS:")
    for p in paths:
        print(p)
