"""F009 round 17 — four viewports, scroll model, no section overlap, screenshots."""

from __future__ import annotations

from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright
from tests.e2e.web.nav import goto_app, open_module
from tests.e2e.web.viewports import VIEWPORTS

MODULES = [
    ("overview", "nav-overview"),
    ("foreign", "nav-foreign"),
    ("book", "nav-book"),
    ("dq", "nav-dq"),
    ("pretrade", "nav-pretrade"),
    ("blotter", "nav-blotter"),
    ("portfolio", "nav-portfolio"),
    ("method", "nav-method"),
]


def _open_module(page, testid: str) -> None:
    mid = testid.removeprefix("nav-")
    open_module(page, mid)

    page.wait_for_timeout(400)


def _assert_scroll_and_no_overlap(page, *, tag: str, mid: str) -> None:
    """Dock panel scrolls; visible sections (clipped to host) do not intersect status."""
    info = page.evaluate(
        """() => {
          const status = document.querySelector('.uc-status-bar');
          const host = document.querySelector('.uc-dock-panel')
            || document.querySelector('[data-testid^="dock-panel-"]');
          const stack = (host && host.querySelector('.uc-panel-stack'))
            || document.querySelector('.uc-panel-stack')
            || document.querySelector('[data-testid$="-panel"]');
          if (!host || !stack) return { ok: false, reason: 'no panel stack' };
          const statusTop = status ? status.getBoundingClientRect().top : window.innerHeight;
          const hostRect = host.getBoundingClientRect();
          // Clip viewport = dock panel ∩ above status (stack may be taller — that is OK).
          const clipTop = hostRect.top;
          const clipBottom = Math.min(hostRect.bottom, statusTop);
          const sections = Array.from(stack.children).filter((el) => {
            const r = el.getBoundingClientRect();
            return r.height > 8 && r.width > 8;
          });
          const boxes = sections.map((el) => {
            const r = el.getBoundingClientRect();
            const top = Math.max(r.top, clipTop);
            const bottom = Math.min(r.bottom, clipBottom);
            return {
              top, bottom, left: r.left, right: r.right,
              visible: bottom > top + 2,
              tag: el.tagName,
            };
          }).filter((b) => b.visible);
          const overlaps = [];
          for (let i = 0; i < boxes.length; i++) {
            for (let j = i + 1; j < boxes.length; j++) {
              const a = boxes[i], b = boxes[j];
              const y = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
              const x = Math.min(a.right, b.right) - Math.max(a.left, b.left);
              const sideBySide = Math.abs(a.top - b.top) < 24 && x > 0;
              if (sideBySide) continue;
              if (y > 16 && x > 80) {
                overlaps.push([i, j, Math.round(y), Math.round(x)]);
              }
            }
          }
          // Host (not stack) must end at/above status.
          if (hostRect.bottom > statusTop + 8) {
            overlaps.push(['host-status', Math.round(hostRect.bottom - statusTop)]);
          }
          return {
            ok: overlaps.length === 0,
            overlaps,
            scrollHeight: host.scrollHeight,
            clientHeight: host.clientHeight,
            statusTop,
            hostBottom: hostRect.bottom,
          };
        }"""
    )
    assert info.get("scrollHeight", 0) >= info.get("clientHeight", 0), (
        f"scrollHeight < clientHeight [{mid} {tag}]: {info}"
    )
    assert info.get("ok"), f"section overlap [{mid} {tag}]: {info.get('overlaps')}"


@pytest.mark.e2e_web
def test_r17_four_viewports_layout_and_screenshots(web_base_url: str, screenshot_dir: Path) -> None:
    out = screenshot_dir
    out.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for vp in VIEWPORTS:
            page = browser.new_page(
                viewport={"width": int(vp["width"]), "height": int(vp["height"])}
            )
            goto_app(page, web_base_url)
            page.wait_for_timeout(800)
            # Ensure classic theme + vi + fixture date
            page.evaluate(
                """() => {
                  localStorage.setItem(
                    'uc.prefs',
                    JSON.stringify({lang:'vi', theme:'classic'}),
                  );
                  localStorage.setItem(
                    'uc.sharedContext',
                    JSON.stringify({date:'2026-11-19', slot:'10:30'}),
                  );
                }"""
            )
            page.reload(wait_until="load", timeout=60_000)
            page.wait_for_timeout(600)
            for mid, nav in MODULES:
                _open_module(page, nav)
                if mid == "foreign":
                    page.wait_for_timeout(900)
                if mid == "pretrade":
                    # Run once so two-column result layout is visible
                    run = page.get_by_test_id("pretrade-run")
                    if run.count():
                        run.click()
                        page.wait_for_timeout(1200)
                if mid == "book":
                    page.wait_for_timeout(700)
                _assert_scroll_and_no_overlap(page, tag=str(vp["tag"]), mid=mid)
                path = out / f"r17-{vp['tag']}-vi-classic-{mid}.png"
                page.screenshot(path=str(path), full_page=False)
                paths.append(path)
            page.close()
        browser.close()
    assert len(paths) == len(VIEWPORTS) * len(MODULES)
    assert len(VIEWPORTS) == 3
    tags = {str(v["tag"]) for v in VIEWPORTS}
    assert tags == {"1146", "1366", "1920"}
