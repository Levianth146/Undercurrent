"""F009 round 19 — scroll content container; last panel above status; chart ≥220px."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright
from tests.e2e.web.nav import goto_app
from tests.e2e.web.test_layout_fill import (
    FILL_MODULES,
    MODULES,
    _assert_no_section_overlap,
    _prepare_module,
)

# Owner laptop + common desktop sizes (Part A A3).
SCROLL_VPS = [
    {"width": 1430, "height": 650, "tag": "1430"},
    {"width": 1366, "height": 768, "tag": "1366"},
    {"width": 1920, "height": 1080, "tag": "1920"},
]


def _dock_host_js(mid: str | None = None) -> str:
    """Prefer the module's dock panel so scroll/assert hit the visible stack."""
    if mid:
        return (
            f'document.querySelector(\'[data-testid="dock-panel-{mid}"]\')'
            " || document.querySelector('.uc-dock-panel')"
            " || document.querySelector('[data-testid^=\"dock-panel-\"]')"
        )
    return (
        "document.querySelector('.uc-dock-panel')"
        " || document.querySelector('[data-testid^=\"dock-panel-\"]')"
    )


def _scroll_content_to_end(page, *, mid: str | None = None) -> None:
    """Scroll the module dock scroller; retry once after layout/chart settle."""
    sel = _dock_host_js(mid)
    for _ in range(2):
        page.evaluate(
            f"""() => {{
              const host = {sel};
              if (!host) return;
              host.scrollTop = host.scrollHeight;
            }}"""
        )
        page.wait_for_timeout(300)


def _set_scroll_frac(page, *, frac: float, mid: str | None = None) -> None:
    sel = _dock_host_js(mid)
    page.evaluate(
        f"""(frac) => {{
          const host = {sel};
          if (!host) return;
          const max = Math.max(0, host.scrollHeight - host.clientHeight);
          host.scrollTop = Math.round(max * frac);
        }}""",
        frac,
    )
    page.wait_for_timeout(200)


def _assert_last_panel_and_chart(page, *, mid: str, pos: str) -> None:
    """After scroll-end: last panel bottom ≤ status.top; last chart canvas ≥ 220px."""
    sel = _dock_host_js(mid)
    # Charts/grids can grow after first scroll — pin to end again inside the assert.
    bad = page.evaluate(
        f"""() => {{
          const status = document.querySelector('[data-testid="status-bar"]')
            || document.querySelector('.uc-status-bar');
          const statusTop = status
            ? status.getBoundingClientRect().top
            : window.innerHeight;
          const host = {sel};
          if (!host) return {{ reason: 'no_scroll_host' }};
          host.scrollTop = host.scrollHeight;

          const stack = host.querySelector('.uc-panel-stack') || host;
          const children = [...stack.children].filter((el) => {{
            const r = el.getBoundingClientRect();
            return r.height >= 8 && r.width >= 8;
          }});
          if (!children.length) return {{ reason: 'no_sections' }};
          const last = children[children.length - 1];
          const r = last.getBoundingClientRect();
          const name = last.getAttribute('data-uc-section')
            || last.getAttribute('data-testid')
            || last.className?.toString?.().slice(0, 40)
            || last.tagName;

          if (r.bottom > statusTop + 2) {{
            return {{
              reason: 'under_status',
              name,
              bottom: Math.round(r.bottom),
              statusTop: Math.round(statusTop),
              hostScrollTop: host.scrollTop,
              hostScrollHeight: host.scrollHeight,
              hostClientHeight: host.clientHeight,
            }};
          }}

          // Last chart canvas in the module (layout height, not visibility).
          const canvases = [...host.querySelectorAll(
            '[data-testid="chart-frame"] canvas, .uc-chart-body canvas, canvas'
          )];
          if (canvases.length) {{
            const c = canvases[canvases.length - 1];
            const ch = c.getBoundingClientRect().height || c.clientHeight || 0;
            if (ch < 220) {{
              return {{
                reason: 'canvas_too_short',
                name,
                canvasH: Math.round(ch),
                statusTop: Math.round(statusTop),
              }};
            }}
          }}

          return null;
        }}"""
    )
    assert not bad, f"last panel / chart [{mid}/{pos}]: {bad}"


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
                    page.wait_for_timeout(800)
                for pos, frac in (("top", 0.0), ("middle", 0.5), ("bottom", 1.0)):
                    if pos == "bottom":
                        _scroll_content_to_end(page, mid=mid)
                    else:
                        _set_scroll_frac(page, frac=frac, mid=mid)
                    if mid in FILL_MODULES:
                        _assert_no_section_overlap(page, mid=f"{mid}:{pos}")
                    if pos == "bottom":
                        _assert_last_panel_and_chart(page, mid=mid, pos=pos)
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
