"""Playwright smoke — overview + status bar (always runs via web_base_url fixture)."""

from __future__ import annotations

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright
from tests.e2e.web.nav import goto_app


@pytest.mark.e2e_web
def test_overview_smoke(web_base_url: str) -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        goto_app(page, web_base_url)
        page.wait_for_selector("text=Undercurrent", timeout=15_000)
        page.wait_for_selector("[data-testid='status-bar']")
        page.wait_for_selector("[data-testid='sessions-grid']")
        browser.close()
