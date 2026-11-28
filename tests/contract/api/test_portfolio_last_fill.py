"""GET /v1/portfolio/{code} reports the last ledger fill at or before the viewed clock."""

from __future__ import annotations

from datetime import datetime

import pytest


@pytest.mark.asyncio
@pytest.mark.parametrize(("day", "slot"), [("2026-11-19", "10:30"), ("2026-11-19", "15:00")])
async def test_last_fill_ts_is_point_in_time(api_client, day: str, slot: str) -> None:
    r = await api_client.get("/v1/portfolio/sim_default", params={"date": day, "at": slot})
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert "last_fill_ts" in data
    last = data["last_fill_ts"]
    if last is None:
        assert data["same_day_trades"] == []
        return
    assert datetime.fromisoformat(last) <= datetime.fromisoformat(data["as_of"])
    for trade in data["same_day_trades"]:
        assert datetime.fromisoformat(trade["ts"]) <= datetime.fromisoformat(last)


@pytest.mark.asyncio
async def test_last_fill_ts_null_before_any_fill(api_client) -> None:
    """Before the first stored session there is no fill, so the field is null, not now()."""
    r = await api_client.get("/v1/portfolio/sim_default", params={"date": "2020-01-02"})
    assert r.status_code == 200, r.text
    assert r.json()["data"]["last_fill_ts"] is None
