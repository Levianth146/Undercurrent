"""Contract: walk_levels on POST /v1/pretrade when Q_vis > 0."""

from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_pretrade_walk_levels_shape(api_client) -> None:
    body = {
        "symbol": "VIC",
        "side": "BUY",
        "notional": "1000000000",
        "as_of": "2026-11-16T13:04:03.385+07:00",
        "portfolio": "sim_default",
    }
    r = await api_client.post("/v1/pretrade", json=body)
    if r.status_code == 422:
        pytest.skip(f"fixture pretrade unavailable: {r.text}")
    assert r.status_code == 200, r.text
    data = r.json().get("data") or {}
    levels = data.get("walk_levels")
    assert isinstance(levels, list)
    q_vis = int(data.get("Q_vis") or 0)
    if q_vis > 0:
        assert levels, "walk_levels required when Q_vis > 0"
        assert sum(int(x["qty_taken"]) for x in levels) == q_vis
        for row in levels:
            assert "level" in row and "price" in row and "qty_taken" in row
            assert "qty_visible" in row
            assert isinstance(row["price"], str)
            assert int(row["qty_visible"]) >= int(row["qty_taken"])
