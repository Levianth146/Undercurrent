"""E2E screenshots: OrderDetail (order 42) + book event inspectors."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import text

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright
from tests.e2e.web.nav import goto_app, open_module

from undercurrent.store.db import make_engine


def _pull_event_id(session_date: str, symbol: str, net_cancel: int) -> int:
    from undercurrent.execution.integrity import active_engine_config_hash

    eng = make_engine()
    chash = active_engine_config_hash()
    with eng.connect() as conn:
        row = conn.execute(
            text(
                """
                SELECT event_id
                FROM analytics.book_event
                WHERE session_date = CAST(:d AS date)
                  AND kind = 'PULL' AND symbol = :s
                  AND config_hash = :h
                  AND (details->>'net_cancel')::bigint = :nc
                ORDER BY event_id
                LIMIT 1
                """
            ),
            {"d": session_date, "s": symbol, "nc": net_cancel, "h": chash},
        ).first()
    assert row, f"missing PULL {symbol} nc={net_cancel} on {session_date} cfg={chash[:8]}"
    return int(row[0])


@pytest.mark.e2e_web
def test_order_detail_and_book_inspectors(web_base_url: str, screenshot_dir: Path) -> None:
    out = screenshot_dir
    eid_16 = _pull_event_id("2026-11-16", "VIC", 6700)
    eid_20 = _pull_event_id("2026-11-20", "VIC", 18600)

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        goto_app(page, web_base_url)
        page.wait_for_selector("text=Undercurrent", timeout=15_000)
        page.get_by_test_id("theme-select").select_option("classic")
        page.get_by_test_id("lang-select").select_option("vi")

        # --- OrderDetail for order 42 ---
        open_module(page, "blotter")
        page.wait_for_timeout(1000)
        row42 = page.locator(".ag-center-cols-container .ag-row").filter(has_text="42")
        assert row42.count() >= 1, "sim order 42 must exist for screenshot"
        row42.first.click()
        page.wait_for_selector("[data-testid='order-detail']", timeout=15_000)
        page.wait_for_selector("[data-testid='order-forecast']", timeout=10_000)
        # Live fills endpoint (follow pages) must cover the full series
        fills_all: list[dict] = []
        cursor = None
        for _ in range(20):
            q = f"{web_base_url}/v1/sim/orders/42/fills?limit=50"
            if cursor:
                q += f"&cursor={cursor}"
            fr = page.request.get(q)
            assert fr.ok, fr.status
            fj = fr.json()
            fills_all.extend((fj.get("data") or {}).get("items") or [])
            cursor = fj.get("next_cursor")
            if not cursor:
                break
        assert len(fills_all) >= 150, f"expected many fills, got {len(fills_all)}"
        assert sum(int(f.get("qty") or 0) for f in fills_all) == 40300

        detail_el = page.get_by_test_id("order-detail")
        page.wait_for_function(
            """() => {
              const el = document.querySelector('[data-testid=order-detail]');
              return el && Number(el.getAttribute('data-cum-last')) === 40300;
            }""",
            timeout=15_000,
        )
        cum_last = int(detail_el.get_attribute("data-cum-last") or "0")
        cum_ts = detail_el.get_attribute("data-cum-ts") or ""
        fills_n = int(detail_el.get_attribute("data-fills-n") or "0")
        assert cum_last == 40300, cum_last
        assert fills_n == len(fills_all), (fills_n, len(fills_all))
        # Day-order: last fill on decision session 2026-11-16 (HCM).
        assert cum_ts, "missing data-cum-ts"
        from datetime import UTC, datetime
        from zoneinfo import ZoneInfo

        ms = int(cum_ts)
        clock = datetime.fromtimestamp(ms / 1000, tz=UTC).astimezone(
            ZoneInfo("Asia/Ho_Chi_Minh")
        )
        assert clock.date().isoformat() == "2026-11-16", clock.isoformat()
        assert 9 <= clock.hour <= 14, clock.isoformat()

        forecast = page.get_by_test_id("order-forecast").inner_text()
        # vi locale: 16,18 / 30,35
        assert ("16.18" in forecast or "16,18" in forecast) and (
            "30.3" in forecast or "30,3" in forecast
        ), forecast
        fee = page.get_by_test_id("order-fee").inner_text()
        assert fee not in {"—", "0", ""}, fee
        detail = detail_el.inner_text()
        assert "blotter." not in detail, f"raw i18n key in OrderDetail: {detail[:200]}"
        path_od = out / "vi-classic-order-detail-42.png"
        page.screenshot(path=str(path_od), full_page=False)
        assert path_od.is_file() and path_od.stat().st_size > 1000

        # --- VIC PULL 2026-11-16 (historically event 2464; net_cancel 6700) ---
        page.get_by_test_id("context-date").fill("2026-11-16")
        page.get_by_test_id("context-slot").select_option("13:30")
        open_module(page, "book")
        page.wait_for_timeout(800)
        resp = page.request.get(f"{web_base_url}/v1/book/events/{eid_16}")
        assert resp.ok, f"book event {eid_16} missing: {resp.status}"
        body = resp.json().get("data") or {}
        assert (body.get("book_before") or {}).get("ask"), "before ask empty"
        assert (body.get("book_after") or {}).get("ask"), "after ask empty"
        page.evaluate(
            """(id) => window.dispatchEvent(
                 new CustomEvent('uc:open-book-event', { detail: { eventId: id } }))""",
            eid_16,
        )
        page.wait_for_selector("[data-testid='book-inspector']", timeout=15_000)
        page.wait_for_timeout(500)
        path_16 = out / "vi-classic-book-inspector-2464-vic-2026-11-16.png"
        page.screenshot(path=str(path_16), full_page=False)
        assert path_16.is_file() and path_16.stat().st_size > 1000

        # --- VIC PULL 2026-11-20 at 240,700 (net_cancel 18600) ---
        page.get_by_test_id("context-date").fill("2026-11-20")
        page.get_by_test_id("context-slot").select_option("13:30")
        open_module(page, "book")
        page.wait_for_timeout(800)
        resp20 = page.request.get(f"{web_base_url}/v1/book/events/{eid_20}")
        assert resp20.ok, f"book event {eid_20} missing: {resp20.status}"
        body20 = resp20.json().get("data") or {}
        assert (body20.get("book_before") or {}).get("ask"), "before ask empty (20)"
        assert (body20.get("book_after") or {}).get("ask"), "after ask empty (20)"
        page.evaluate(
            """(id) => window.dispatchEvent(
                 new CustomEvent('uc:open-book-event', { detail: { eventId: id } }))""",
            eid_20,
        )
        page.wait_for_selector("[data-testid='book-inspector']", timeout=15_000)
        page.wait_for_timeout(500)
        path_20 = out / "vi-classic-book-inspector-vic-240700-2026-11-20.png"
        page.screenshot(path=str(path_20), full_page=False)
        assert path_20.is_file() and path_20.stat().st_size > 1000

        print("SCREENSHOTS:")
        for pth in (path_od, path_16, path_20):
            print(pth)
        browser.close()
