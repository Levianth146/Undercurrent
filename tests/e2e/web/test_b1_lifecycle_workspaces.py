"""B1 — workspaces + order 42 lifecycle strip; screenshots at 1146×600."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright
from tests.e2e.web.nav import app_url, goto_app, open_module

WORKSPACES = ["front", "back", "risk", "ops"]


@pytest.mark.e2e_web
def test_order_42_lifecycle_six_steps(web_base_url: str, screenshot_dir: Path) -> None:
    out = screenshot_dir
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1146, "height": 600})
        goto_app(page, web_base_url, "/app/order/42")
        page.get_by_test_id("theme-select").select_option("classic")
        page.get_by_test_id("lang-select").select_option("vi")
        page.wait_for_selector('[data-testid="lifecycle-strip"][data-order="42"]', timeout=20_000)
        # Wait for API-backed steps (initial render is all "missing" until fetch).
        page.wait_for_selector(
            '[data-testid="lifecycle-step-pretrade"][data-status="ok"]',
            timeout=20_000,
        )
        for step in ("pretrade", "order", "fill", "tca", "position", "risk"):
            loc = page.get_by_test_id(f"lifecycle-step-{step}")
            assert loc.count() == 1, f"missing lifecycle step {step}"
            assert loc.get_attribute("data-status") == "ok", f"step {step} not ok"
        # Prefer order detail / grid populated before screenshot
        page.wait_for_selector('[data-testid="order-detail"], .ag-row', timeout=20_000)
        page.wait_for_timeout(500)
        path = out / "b1-lifecycle-order-42-1146.png"
        page.screenshot(path=str(path), full_page=False)
        assert path.stat().st_size > 1000
        browser.close()


@pytest.mark.e2e_web
def test_workspace_screenshots_1146(web_base_url: str, screenshot_dir: Path) -> None:
    out = screenshot_dir
    paths: list[Path] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1146, "height": 600})
        goto_app(page, web_base_url)
        page.get_by_test_id("theme-select").select_option("classic")
        page.get_by_test_id("lang-select").select_option("vi")
        page.get_by_test_id("context-date").fill("2026-11-19")
        for ws in WORKSPACES:
            page.get_by_test_id(f"ws-{ws}").click()
            page.wait_for_timeout(600)
            # Ensure at least one module nav is visible in this workspace
            assert page.locator('[data-testid^="nav-"]').count() >= 1
            path = out / f"b1-workspace-{ws}-1146.png"
            page.screenshot(path=str(path), full_page=False)
            paths.append(path)
        # Wordmark → landing
        page.get_by_test_id("wordmark").click()
        page.wait_for_selector('[data-testid="landing-placeholder"]', timeout=10_000)
        page.get_by_test_id("landing-enter-app").click()
        page.wait_for_selector('[data-testid="menu-bar"]', timeout=10_000)
        browser.close()
    missing = [p for p in paths if not p.is_file() or p.stat().st_size < 1000]
    assert not missing, f"missing screenshots: {missing}"


@pytest.mark.e2e_web
def test_deep_links(web_base_url: str) -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1146, "height": 600})
        page.goto(app_url(web_base_url, "/"), wait_until="load", timeout=60_000)
        page.wait_for_selector('[data-testid="landing-placeholder"]', timeout=15_000)
        goto_app(page, web_base_url, "/app/front/foreign")
        assert page.get_by_test_id("nav-foreign").get_attribute("data-active") == "1"
        goto_app(page, web_base_url, "/app/symbol/VIC")
        page.wait_for_selector('[data-testid="menu-bar"]', timeout=15_000)
        open_module(page, "pipeline")
        page.wait_for_selector('[data-testid="pipeline-panel"]', timeout=15_000)
        browser.close()
