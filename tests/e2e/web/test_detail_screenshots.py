"""E2E screenshots: OrderDetail (order 42) + book event inspectors."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright

# Current DB id for the VIC PULL on 2026-11-16 (legacy local id was 2464).
VIC_PULL_16_EVENT_ID = 253101


@pytest.mark.e2e_web
def test_order_detail_and_book_inspectors(web_base_url: str, screenshot_dir: Path) -> None:
    out = screenshot_dir
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.goto(web_base_url, wait_until="networkidle")
        page.wait_for_selector("text=Undercurrent", timeout=15_000)
        page.get_by_test_id("theme-select").select_option("classic")
        page.get_by_test_id("lang-select").select_option("vi")

        # --- OrderDetail for order 42 ---
        page.get_by_test_id("nav-blotter").click()
        page.wait_for_timeout(1000)
        row42 = page.locator(".ag-center-cols-container .ag-row").filter(has_text="42")
        assert row42.count() >= 1, "sim order 42 must exist for screenshot"
        row42.first.click()
        page.wait_for_selector("[data-testid='order-detail']", timeout=15_000)
        path_od = out / "vi-classic-order-detail-42.png"
        page.screenshot(path=str(path_od), full_page=False)
        assert path_od.is_file() and path_od.stat().st_size > 1000

        # --- Book event inspector: one 2026-11-19 event ---
        page.get_by_test_id("context-date").fill("2026-11-19")
        page.get_by_test_id("context-slot").fill("10:30")
        page.get_by_test_id("nav-book").click()
        page.wait_for_timeout(1200)
        page.locator(".ag-center-cols-container .ag-row").first.click()
        page.wait_for_selector("[data-testid='book-inspector']", timeout=15_000)
        path_19 = out / "vi-classic-book-inspector-2026-11-19.png"
        page.screenshot(path=str(path_19), full_page=False)
        assert path_19.is_file() and path_19.stat().st_size > 1000

        # --- VIC PULL on 2026-11-16 (event 253101; historically referred as 2464) ---
        page.get_by_test_id("context-date").fill("2026-11-16")
        page.get_by_test_id("context-slot").fill("13:04")
        page.get_by_test_id("nav-book").click()
        page.wait_for_timeout(800)
        eid = VIC_PULL_16_EVENT_ID
        resp = page.request.get(f"{web_base_url}/v1/book/events/{eid}")
        assert resp.ok, f"book event {eid} missing: {resp.status}"
        # AG Grid virtualizes — open inspector via app event (avoids scroll hunt)
        page.evaluate(
            """(id) => window.dispatchEvent(
                 new CustomEvent('uc:open-book-event', { detail: { eventId: id } }))""",
            eid,
        )
        page.wait_for_selector("[data-testid='book-inspector']", timeout=15_000)
        path_16 = out / "vi-classic-book-inspector-2464-vic-2026-11-16.png"
        page.screenshot(path=str(path_16), full_page=False)
        assert path_16.is_file() and path_16.stat().st_size > 1000

        print("SCREENSHOTS:")
        for pth in (path_od, path_19, path_16):
            print(pth)
        browser.close()
