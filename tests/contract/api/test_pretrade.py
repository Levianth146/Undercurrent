"""Pretrade contract smoke."""

from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_pretrade_validation(api_client) -> None:
    r = await api_client.post("/v1/pretrade", json={"symbol": "VIC", "side": "BUY"})
    assert r.status_code == 422
