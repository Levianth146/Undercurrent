"""B2 input controls: session date picker, symbol combobox, pretrade quantity mode."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright
from tests.e2e.web.nav import goto_app

_TRUNCATED_JS = """(sel) => {
  const out = [];
  const q = ['label', 'button', 'span'].map((t) => sel + ' ' + t).join(', ');
  for (const el of document.querySelectorAll(q)) {
    if (el.offsetParent !== null && el.scrollWidth > el.clientWidth + 1
        && getComputedStyle(el).overflow !== 'visible') {
      out.push(el.textContent.trim().slice(0, 40));
    }
    if ((el.textContent || '').includes('…') && el.tagName === 'LABEL') out.push(el.textContent);
  }
  return out;
}"""


@pytest.mark.e2e_web
def test_pretrade_inputs_flow(web_base_url: str, screenshot_dir: Path) -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1146, "height": 600})
        goto_app(page, web_base_url, "/app/front/pretrade?date=2026-11-19")
        page.get_by_test_id("lang-select").select_option("vi")
        page.wait_for_selector("[data-testid='pretrade-form']", timeout=15_000)
        date = page.get_by_test_id("context-date")
        assert date.input_value() == "2026-11-19"
        bar = page.evaluate(
            "() => { const b = document.querySelector('[data-testid=\"context-bar\"]');"
            " return b.scrollWidth - b.clientWidth; }"
        )
        assert bar <= 0, f"context bar clips {bar}px at 1146"

        # ◀ / ▶ step over stored sessions only; 21–24/11 have none (weekend + holiday)
        page.get_by_test_id("context-date-prev").click()
        assert date.input_value() == "2026-11-18"
        page.get_by_test_id("context-date-next").click()
        assert date.input_value() == "2026-11-19"
        date.focus()
        page.keyboard.press("ArrowRight")
        assert date.input_value() == "2026-11-20"
        page.keyboard.press("ArrowRight")
        assert date.input_value() == "2026-11-23"
        page.keyboard.press("ArrowLeft")
        assert date.input_value() == "2026-11-20"

        page.get_by_test_id("context-date-cal").click()
        page.wait_for_selector("[data-testid='context-cal']")
        assert page.get_by_test_id("context-cal-day-2026-11-21").is_disabled()
        holiday = page.get_by_test_id("context-cal-day-2026-11-24")
        assert holiday.is_disabled() and holiday.get_attribute("data-holiday") is not None
        page.get_by_test_id("context-cal-day-2026-11-19").click()
        assert date.input_value() == "2026-11-19"
        assert page.get_by_test_id("pretrade-eval-time").inner_text().startswith("19/11/2026 ")

        # Symbol combobox: type-ahead, arrows, Enter; unknown symbol blocks submit
        sym = page.get_by_test_id("pretrade-symbol")
        sym.click()
        sym.press_sequentially("XYZ")
        assert page.get_by_test_id("pretrade-run").is_disabled()
        assert page.get_by_test_id("pretrade-form-error").is_visible()
        sym.fill("")
        sym.press_sequentially("VN")
        page.wait_for_selector("[data-testid='pretrade-symbol-option-VNM']")
        sym.press("Enter")
        assert sym.input_value() == "VNM"
        sym.fill("")
        sym.press_sequentially("VI")
        page.wait_for_selector("[data-testid='pretrade-symbol-option-VIC']")
        page.get_by_test_id("pretrade-symbol-option-VIC").click()
        assert sym.input_value() == "VIC"

        # Quantity mode: notional becomes a derived read-only value
        page.get_by_test_id("pretrade-mode-qty").click()
        assert page.get_by_test_id("pretrade-mode-qty").get_attribute("aria-checked") == "true"
        assert page.get_by_test_id("pretrade-notional").count() == 0
        qty = page.get_by_test_id("pretrade-qty")
        qty.fill("41.650")
        assert page.get_by_test_id("pretrade-run").is_disabled()
        qty.fill("")
        qty.press_sequentially("41600")
        assert qty.input_value() == "41.600"
        page.wait_for_function(
            "() => /≈ .*\\d/.test(document.querySelector("
            "\"[data-testid='pretrade-notional-derived']\").innerText)"
        )

        rho = page.get_by_test_id("pretrade-rho")
        assert rho.input_value() == "0,10"
        page.get_by_test_id("pretrade-rho-inc").click()
        assert rho.input_value() == "0,15"
        page.get_by_test_id("pretrade-rho-dec").click()

        truncated = page.evaluate(_TRUNCATED_JS, "[data-testid='pretrade-form']")
        assert truncated == [], truncated

        page.get_by_test_id("pretrade-run").click()
        page.wait_for_selector(
            "[data-testid='pretrade-result-layout'][data-result-q='41600']", timeout=30_000
        )
        page.wait_for_selector("[data-testid='pretrade-run']:not([disabled])")
        assert "41.600" in page.get_by_test_id("pretrade-context-strip").inner_text()
        page.screenshot(path=str(screenshot_dir / "b2-pretrade-qty-1146.png"), full_page=False)
        browser.close()


@pytest.mark.e2e_web
def test_symbol_combobox_in_cmdk_book_foreign(web_base_url: str) -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1366, "height": 768})
        goto_app(page, web_base_url, "/app/front/book?date=2026-11-19")
        page.get_by_test_id("lang-select").select_option("vi")
        box = page.get_by_test_id("book-symbol")
        box.click()
        box.fill("")
        box.press_sequentially("SS")
        page.wait_for_selector("[data-testid='book-symbol-option-SSI']")
        page.keyboard.press("ArrowDown")
        page.keyboard.press("Enter")
        assert box.input_value() in {"SSB", "SSI"}

        goto_app(page, web_base_url, "/app/front/foreign?symbol=VNM&date=2026-11-16")
        page.wait_for_selector("[data-testid='foreign-symbol']", timeout=15_000)
        assert page.get_by_test_id("foreign-symbol").input_value() == "VNM"

        page.keyboard.press("Control+k")
        cmdk = page.get_by_test_id("cmdk-input")
        cmdk.fill("mch")
        page.wait_for_selector("[data-testid='cmdk-symbol-MCH']")
        assert page.locator("[data-testid='cmdk-symbol-BCM']").count() == 0
        cmdk.press("Enter")
        page.wait_for_function("() => location.href.includes('MCH')", timeout=10_000)
        browser.close()
