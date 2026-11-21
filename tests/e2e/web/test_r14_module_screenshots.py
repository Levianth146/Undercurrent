"""F009 round 14 — every module at 1440/1920 × vi-classic / en-desk."""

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

VIEWPORTS = [
    {"width": 1440, "height": 900, "tag": "1440"},
    {"width": 1920, "height": 1080, "tag": "1920"},
]

THEMES = [
    {"lang": "vi", "theme": "classic", "tag": "vi-classic"},
    {"lang": "en", "theme": "desk", "tag": "en-desk"},
]


def _open(page, mid: str) -> None:
    page.get_by_test_id(f"nav-{mid}").click()
    page.wait_for_timeout(350)
    if mid == "blotter":
        page.wait_for_selector("[data-testid='blotter-panel']", timeout=15_000)
        page.wait_for_timeout(700)
    elif mid == "dq":
        page.wait_for_selector("[data-testid='dq-kpi']", timeout=15_000)
        page.wait_for_timeout(500)
    elif mid == "pretrade":
        page.wait_for_selector("[data-testid='pretrade-panel']", timeout=15_000)
        btn = page.query_selector("[data-testid='pretrade-run']")
        if btn:
            btn.click()
            page.wait_for_timeout(900)
    else:
        page.wait_for_timeout(500)


@pytest.mark.e2e_web
def test_r14_all_module_screenshots(web_base_url: str, screenshot_dir: Path) -> None:
    out = screenshot_dir
    paths: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for vp in VIEWPORTS:
            for th in THEMES:
                page = browser.new_page(
                    viewport={"width": vp["width"], "height": vp["height"]}
                )
                page.goto(web_base_url, wait_until="networkidle")
                page.wait_for_selector("text=Undercurrent", timeout=15_000)
                page.get_by_test_id("theme-select").select_option(th["theme"])
                page.get_by_test_id("lang-select").select_option(th["lang"])
                page.get_by_test_id("context-date").fill("2026-11-19")
                page.get_by_test_id("context-slot").select_option("10:30")
                # Nav chrome
                tree = page.get_by_test_id("module-tree")
                assert tree.is_visible()
                tw = page.evaluate(
                    """() => {
                      const el = document.querySelector('[data-testid="module-tree"]');
                      return el ? Math.round(el.getBoundingClientRect().width) : 0;
                    }"""
                )
                assert tw == 220, f"nav width {tw} != 220"
                assert page.get_by_test_id("module-tree-footer").is_visible()

                for mid in MODULES:
                    _open(page, mid)
                    path = out / f"r14-{vp['tag']}-{th['tag']}-{mid}.png"
                    page.screenshot(path=str(path), full_page=False)
                    paths.append(str(path))
                page.close()
        browser.close()
    assert len(paths) == len(VIEWPORTS) * len(THEMES) * len(MODULES)
    for p in paths:
        assert Path(p).stat().st_size > 5_000, p
