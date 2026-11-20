"""E2E matrix stub: vi+classic and en+desk when WEB_BASE_URL is set."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright

MODULES = [
    "Tổng quan",
    "Dòng ngoại",
    "Toàn vẹn sổ lệnh",
    "Trước giao dịch",
    "Lệnh mô phỏng",
    "Danh mục",
    "Đánh giá batch",
    "Phương pháp",
]


@pytest.mark.e2e_web
def test_all_modules_vi_classic_and_en_desk() -> None:
    base = os.environ.get("WEB_BASE_URL")
    if not base:
        pytest.skip("WEB_BASE_URL not set")
    out = Path(os.environ.get("WEB_SCREENSHOT_DIR", "report/figures/web"))
    out.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.goto(base, wait_until="networkidle")
        page.wait_for_selector("text=Undercurrent")
        for label in MODULES:
            page.get_by_role("button", name=label).first.click()
            page.screenshot(path=str(out / f"vi-classic-{label[:12].replace(' ', '_')}.png"))
        # switch en + desk via selects
        page.locator("select").nth(1).select_option("en")
        page.locator("select").nth(0).select_option("desk")
        for label in [
            "Overview",
            "Foreign flow",
            "Book integrity",
            "Pre-trade",
            "Sim orders",
            "Portfolio",
            "Batch eval",
            "Method",
        ]:
            page.get_by_role("button", name=label).first.click()
            page.screenshot(path=str(out / f"en-desk-{label.replace(' ', '_')}.png"))
        browser.close()
