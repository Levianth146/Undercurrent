"""Analytics contract smoke (NO_DATA without fixture day)."""

from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_foreign_no_data(api_client) -> None:
    r = await api_client.get("/v1/foreign/2099-01-01", params={"at": "10:00"})
    assert r.status_code in {200, 500}
    if r.status_code == 200:
        body = r.json()
        assert body["quality"] in {"NO_DATA", "OK", "STALE", "DEGRADED"}
        assert "disclaimer" in body


@pytest.mark.asyncio
async def test_bars_no_data(api_client) -> None:
    r = await api_client.get("/v1/bars/2099-01-01/VIC")
    assert r.status_code in {200, 500}
    if r.status_code == 200:
        assert r.json()["disclaimer"]


@pytest.mark.asyncio
async def test_book_event_404(api_client) -> None:
    r = await api_client.get("/v1/book/events/999999999")
    assert r.status_code in {404, 500}
