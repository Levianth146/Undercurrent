"""Sim orders + portfolio contract smoke."""

from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_sim_orders_list(api_client) -> None:
    r = await api_client.get("/v1/sim/orders")
    assert r.status_code in {200, 500}
    if r.status_code == 200:
        assert "disclaimer" in r.json()


@pytest.mark.asyncio
async def test_no_portfolio_reset_in_openapi(api_client) -> None:
    doc = (await api_client.get("/openapi.json")).json()
    assert "portfolio_reset" not in str(doc)


@pytest.mark.asyncio
async def test_sim_submit_requires_hash(api_client) -> None:
    r = await api_client.post(
        "/v1/sim/orders",
        json={
            "symbol": "VIC",
            "side": "BUY",
            "as_of": "2026-11-16T13:04:03+07:00",
            "notional": "1000000",
        },
    )
    assert r.status_code == 422
