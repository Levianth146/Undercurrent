"""Pretrade contract smoke."""

from __future__ import annotations

from decimal import Decimal

import pytest


@pytest.mark.asyncio
async def test_pretrade_validation(api_client) -> None:
    r = await api_client.post("/v1/pretrade", json={"symbol": "VIC", "side": "BUY"})
    assert r.status_code == 422


@pytest.mark.asyncio
async def test_pretrade_context_states_the_snapshot_price_band(api_client) -> None:
    r = await api_client.get(
        "/v1/pretrade/context",
        params={"symbol": "VIC", "as_of": "2026-11-26T13:30:00+07:00"},
    )
    assert r.status_code == 200
    data = r.json()["data"]
    if not data["book"]["bid"]:
        pytest.skip("session 2026-11-26 not in this database")
    floor, ceil = Decimal(data["floor_px"]), Decimal(data["ceil_px"])
    assert floor < Decimal(data["book"]["bid"][0]["px"]) < ceil
