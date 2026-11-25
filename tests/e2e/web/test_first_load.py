"""T058 — first interactive load < 2s against local API+SPA."""

from __future__ import annotations

import time

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright
from tests.e2e.web.nav import goto_app, open_module


@pytest.mark.e2e_web
def test_first_load_under_2s(web_base_url: str) -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        t0 = time.perf_counter()
        goto_app(page, web_base_url)
        page.wait_for_selector("[data-testid='module-tree']", timeout=10_000)
        page.wait_for_selector("[data-testid='status-bar']", timeout=10_000)
        # Interactive: can open a module
        open_module(page, "overview")
        elapsed = time.perf_counter() - t0
        browser.close()
    print(f"FIRST_LOAD_S={elapsed:.3f}")
    assert elapsed < 2.0, f"first interactive load {elapsed:.3f}s >= 2s"
