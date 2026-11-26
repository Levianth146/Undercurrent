"""B1/B1b — workspaces, lifecycle step navigation (?order=), cancelled order N/A; 1146×600."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import expect, sync_playwright
from tests.e2e.web.nav import app_url, goto_app, open_module

WORKSPACES = ["front", "back", "risk", "ops"]
WORKSPACE_READY = {
    "front": '[data-testid="market-strip"]',
    "back": '[data-testid="blotter-grid"] .ag-row',
    "risk": '[data-testid="risk-limits-grid"] .ag-row',
    "ops": '[data-testid="dq-panel"]',
}
STEP_TARGET = {
    "pretrade": ("front", "pretrade"),
    "order": ("back", "blotter"),
    "fill": ("back", "blotter"),
    "tca": ("back", "blotter"),
    "position": ("back", "portfolio"),
    "risk": ("risk", "riskOverview"),
}


def _vi(page) -> None:
    page.get_by_test_id("theme-select").select_option("classic")
    page.get_by_test_id("lang-select").select_option("vi")


def _assert_at(page, ws: str, mid: str, order: str) -> None:
    page.wait_for_url(f"**/app/{ws}/{mid}?order={order}", timeout=10_000)
    url = urlparse(page.url)
    assert url.path == f"/app/{ws}/{mid}", page.url
    assert parse_qs(url.query).get("order") == [order], page.url
    expect(page.get_by_test_id(f"ws-{ws}")).to_have_attribute("data-active", "1")
    expect(page.get_by_test_id(f"nav-{mid}")).to_have_attribute("data-active", "1")
    expect(page.get_by_test_id("lifecycle-strip")).to_have_attribute("data-order", order)


@pytest.mark.e2e_web
def test_order_42_lifecycle_click_every_step(web_base_url: str, screenshot_dir: Path) -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1146, "height": 600})
        goto_app(page, web_base_url, "/app/order/42")
        _vi(page)
        page.wait_for_selector('[data-testid="lifecycle-strip"][data-order="42"]', timeout=20_000)
        page.wait_for_selector(
            '[data-testid="lifecycle-step-pretrade"][data-status="ok"]', timeout=20_000
        )
        for step in STEP_TARGET:
            loc = page.get_by_test_id(f"lifecycle-step-{step}")
            assert loc.get_attribute("data-status") == "ok", f"step {step} not ok"
        # Opening the order moves the shared context to its session.
        page.wait_for_function(
            "() => document.querySelector('[data-testid=\"context-date\"]')"
            "?.value === '2026-11-16'",
            timeout=10_000,
        )
        page.wait_for_selector('[data-testid="order-detail"]', timeout=20_000)
        page.wait_for_timeout(500)
        shot = screenshot_dir / "b1b-lifecycle-order-42-1146.png"
        page.screenshot(path=str(shot), full_page=False)
        assert shot.stat().st_size > 1000

        # Click every step in an order that forces a workspace change each time.
        for step in ("pretrade", "order", "position", "risk", "fill", "tca"):
            page.get_by_test_id(f"lifecycle-step-{step}").click()
            ws, mid = STEP_TARGET[step]
            _assert_at(page, ws, mid, "42")
            expect(page.get_by_test_id(f"lifecycle-step-{step}")).to_have_attribute(
                "data-current", "1"
            )
        # Back/forward keeps the focused order.
        page.go_back()
        _assert_at(page, "back", "blotter", "42")
        browser.close()


@pytest.mark.e2e_web
def test_order_47_cancelled_not_applicable(web_base_url: str, screenshot_dir: Path) -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1146, "height": 600})
        goto_app(page, web_base_url, "/app/order/47")
        _vi(page)
        page.wait_for_selector('[data-testid="lifecycle-strip"][data-order="47"]', timeout=20_000)
        page.wait_for_selector(
            '[data-testid="lifecycle-step-order"][data-status="ok"]', timeout=20_000
        )
        for step in ("fill", "tca", "position", "risk"):
            loc = page.get_by_test_id(f"lifecycle-step-{step}")
            assert loc.get_attribute("data-status") == "na", step
            assert "Không áp dụng (lệnh đã hủy)" in (loc.get_attribute("title") or "")
        expect(page.get_by_test_id("lifecycle-na-note")).to_have_text(
            "Không áp dụng (lệnh đã hủy)"
        )
        page.wait_for_function(
            "() => document.querySelector('[data-testid=\"context-date\"]')"
            "?.value === '2026-11-19'",
            timeout=10_000,
        )
        # Position step must not present the account's existing VIC holding.
        page.get_by_test_id("lifecycle-step-position").click()
        _assert_at(page, "back", "portfolio", "47")
        expect(page.get_by_test_id("lifecycle-step-position")).to_have_attribute(
            "data-status", "na"
        )
        page.get_by_test_id("lifecycle-step-order").click()
        _assert_at(page, "back", "blotter", "47")
        page.wait_for_selector('[data-testid="blotter-grid"] .ag-row', timeout=20_000)
        cell = page.locator(
            '[data-testid="blotter-grid"] .ag-center-cols-container .ag-row'
            ':has(.ag-cell[col-id="order_id"]:text-is("47")) .ag-cell[col-id="status"]'
        )
        assert cell.first.inner_text().strip() == "Đã hủy"
        page.wait_for_timeout(500)
        shot = screenshot_dir / "b1b-lifecycle-order-47-1146.png"
        page.screenshot(path=str(shot), full_page=False)
        assert shot.stat().st_size > 1000
        browser.close()


@pytest.mark.e2e_web
def test_lifecycle_strip_only_with_selected_order(web_base_url: str) -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1146, "height": 600})
        goto_app(page, web_base_url, "/app/back/blotter")
        page.wait_for_selector('[data-testid="blotter-grid"] .ag-row', timeout=20_000)
        page.wait_for_timeout(800)
        assert page.get_by_test_id("lifecycle-strip").count() == 0
        page.locator('[data-testid="blotter-grid"] .ag-row').first.click()
        page.wait_for_selector('[data-testid="lifecycle-strip"]', timeout=10_000)
        assert "order=" in page.url
        page.get_by_test_id("lifecycle-clear").click()
        page.wait_for_timeout(300)
        assert page.get_by_test_id("lifecycle-strip").count() == 0
        assert "order=" not in page.url
        browser.close()


@pytest.mark.e2e_web
def test_workspace_screenshots_1146(web_base_url: str, screenshot_dir: Path) -> None:
    out = screenshot_dir
    paths: list[Path] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1146, "height": 600})
        goto_app(page, web_base_url)
        _vi(page)
        page.get_by_test_id("context-date").fill("2026-11-19")
        page.get_by_test_id("context-slot").select_option("14:25")
        # One navigation: workspace tabs live in the top bar; one menu (Phiên) remains.
        assert page.locator('[data-testid="menu-bar"] [data-testid="ws-front"]').count() == 1
        assert page.locator('[data-testid="module-tree"] [data-testid^="ws-"]').count() == 0
        assert page.locator(".uc-menu-drop").count() == 1
        for ws in WORKSPACES:
            page.get_by_test_id(f"ws-{ws}").click()
            page.wait_for_selector(WORKSPACE_READY[ws], timeout=20_000)
            page.wait_for_timeout(1200)
            assert page.locator('[data-testid^="nav-"]').count() >= 1
            path = out / f"b1b-workspace-{ws}-1146.png"
            page.screenshot(path=str(path), full_page=False)
            paths.append(path)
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
        goto_app(page, web_base_url, "/app/risk/riskOverview?order=42")
        page.wait_for_selector('[data-testid="risk-overview-panel"]', timeout=15_000)
        assert page.get_by_test_id("lifecycle-strip").get_attribute("data-order") == "42"
        goto_app(page, web_base_url, "/app/symbol/VIC")
        page.wait_for_selector('[data-testid="menu-bar"]', timeout=15_000)
        open_module(page, "pipeline")
        page.wait_for_selector('[data-testid="pipeline-panel"]', timeout=15_000)
        browser.close()
