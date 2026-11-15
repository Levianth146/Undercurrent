"""Token refresh robustness — retry login; re-login before connect when expired."""

from __future__ import annotations

from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest

from undercurrent.collector.dq_sink import DqSink
from undercurrent.collector.main import ensure_fresh_session, login_with_retry
from undercurrent.common.clock import HCM
from undercurrent.providers.neo.auth import ProviderSession


@pytest.mark.asyncio
async def test_login_fails_once_then_succeeds_no_crash() -> None:
    calls = {"n": 0}

    async def flaky_login(**kwargs: object) -> ProviderSession:
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("login failed: HTTP 401")
        return ProviderSession(
            access_token="new-tok",
            expires_at=datetime.now(tz=HCM) + timedelta(hours=3),
            refresh_lead=timedelta(minutes=15),
            device_id="dev",
        )

    dq = DqSink()
    sess = await login_with_retry(
        flaky_login,
        {},
        dq=dq,
        max_attempts=3,
        backoff_sec=0.01,
    )
    assert sess.access_token == "new-tok"
    assert calls["n"] == 2
    assert any(i.code == "AUTH_REFRESH_FAILED" for i in dq.issues)


@pytest.mark.asyncio
async def test_ensure_fresh_session_relogins_when_expired() -> None:
    expired = ProviderSession(
        access_token="old",
        expires_at=datetime.now(tz=HCM) - timedelta(minutes=1),
        refresh_lead=timedelta(minutes=15),
        device_id="dev",
    )
    fresh = ProviderSession(
        access_token="fresh",
        expires_at=datetime.now(tz=HCM) + timedelta(hours=3),
        refresh_lead=timedelta(minutes=15),
        device_id="dev",
    )
    rest = MagicMock()
    rest.token = "old"
    stream = MagicMock()
    stream.next_handshake_token = None
    writer = MagicMock()
    writer.next_seq = MagicMock(return_value=0)
    writer.write = MagicMock()
    login_fn = AsyncMock(return_value=fresh)

    out = await ensure_fresh_session(
        session=expired,
        rest=rest,
        stream=stream,
        writer=writer,
        conn_id="c1",
        login_fn=login_fn,
        auth_kwargs={},
        handshake_rejected=False,
        dq=DqSink(),
        backoff_sec=0.01,
    )
    assert out.access_token == "fresh"
    assert rest.token == "fresh"
    assert stream.next_handshake_token == "fresh"
    login_fn.assert_awaited()


@pytest.mark.asyncio
async def test_ensure_fresh_after_handshake_reject() -> None:
    ok = ProviderSession(
        access_token="still-valid",
        expires_at=datetime.now(tz=HCM) + timedelta(hours=2),
        refresh_lead=timedelta(minutes=15),
        device_id="dev",
    )
    fresh = ProviderSession(
        access_token="after-403",
        expires_at=datetime.now(tz=HCM) + timedelta(hours=3),
        refresh_lead=timedelta(minutes=15),
        device_id="dev",
    )
    rest = MagicMock()
    stream = MagicMock()
    writer = MagicMock()
    writer.next_seq = MagicMock(return_value=0)
    writer.write = MagicMock()
    login_fn = AsyncMock(return_value=fresh)

    out = await ensure_fresh_session(
        session=ok,
        rest=rest,
        stream=stream,
        writer=writer,
        conn_id="c1",
        login_fn=login_fn,
        auth_kwargs={},
        handshake_rejected=True,
        dq=DqSink(),
        backoff_sec=0.01,
    )
    assert out.access_token == "after-403"
    login_fn.assert_awaited()
