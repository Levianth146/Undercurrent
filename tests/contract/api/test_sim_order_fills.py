"""GET /v1/sim/orders/{id}/fills returns all pages; order 42 cum qty = 40300."""

from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_order_42_fills_follow_cursor(api_client) -> None:
    meta = await api_client.get("/v1/sim/orders/42")
    if meta.status_code == 404:
        pytest.skip("order 42 not in DB")
    assert meta.status_code == 200
    body = meta.json().get("data") or {}
    # Order payload no longer embeds the fill series
    assert body.get("fills") in ([], None) or len(body.get("fills") or []) == 0
    # Scoped to current engine config_hash (stale rebuild fills excluded).
    fills_count = int(body.get("fills_count") or 0)
    if fills_count == 0:
        pytest.skip("no fills under current engine config_hash yet (run cycle)")
    assert fills_count >= 150

    all_fills: list[dict] = []
    cursor = None
    for _ in range(20):
        params: dict = {"limit": 40}
        if cursor:
            params["cursor"] = cursor
        r = await api_client.get("/v1/sim/orders/42/fills", params=params)
        assert r.status_code == 200, r.text
        page = r.json()
        items = (page.get("data") or {}).get("items") or []
        assert len(items) <= 40
        all_fills.extend(items)
        cursor = page.get("next_cursor")
        if not cursor:
            break
    assert cursor is None
    assert len(all_fills) == fills_count
    assert sum(int(f.get("qty") or 0) for f in all_fills) == 40300
    last_ts = str(all_fills[-1].get("ts") or "")
    # Day-order: fills complete on decision session (2026-11-16); +07:00 HCM.
    assert last_ts.startswith("2026-11-16T"), last_ts
    assert "+07:00" in last_ts
