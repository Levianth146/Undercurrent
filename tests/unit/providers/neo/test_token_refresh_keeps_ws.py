"""Token refresh updates REST/next-handshake token without closing live WS."""

from __future__ import annotations

from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest

from undercurrent.collector.main import apply_token_refresh
from undercurrent.common.clock import HCM
from undercurrent.providers.neo.auth import ProviderSession


@pytest.mark.asyncio
async def test_token_refresh_does_not_close_ws() -> None:
    stream = MagicMock()
    stream.close = AsyncMock()
    rest = MagicMock()
    rest.token = "old"
    writer = MagicMock()
    writer.next_seq = MagicMock(return_value=0)
    writer.write = MagicMock()
    session = ProviderSession(
        access_token="old",
        expires_at=datetime.now(tz=HCM) + timedelta(minutes=5),
        refresh_lead=timedelta(minutes=15),
        device_id="dev",
    )
    new = ProviderSession(
        access_token="new",
        expires_at=datetime.now(tz=HCM) + timedelta(hours=3),
        refresh_lead=timedelta(minutes=15),
        device_id="dev",
    )
    login_fn = AsyncMock(return_value=new)
    updated = await apply_token_refresh(
        session=session,
        rest=rest,
        stream=stream,
        writer=writer,
        conn_id="c1",
        login_fn=login_fn,
        auth_kwargs={
            "auth_url": "http://x",
            "username": "u",
            "password": "p",
            "device_id": "dev",
            "refresh_lead_sec": 900,
        },
    )
    assert updated.access_token == "new"
    assert rest.token == "new"
    assert stream.next_handshake_token == "new"
    stream.close.assert_not_awaited()
