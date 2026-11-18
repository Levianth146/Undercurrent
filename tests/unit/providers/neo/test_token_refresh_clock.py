"""Fake-clock: refresh at exp−lead; survives reconnect; reconnect after expiry logs in."""

from __future__ import annotations

import base64
import json
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest

from undercurrent.collector.main import apply_token_refresh, ensure_fresh_session
from undercurrent.common.clock import HCM
from undercurrent.providers.neo.auth import (
    ProviderSession,
    jwt_claims_unverified,
    resolve_expires_at,
)


def _jwt(*, iat: datetime, exp: datetime, sub: str = "u") -> str:
    def b64(obj: dict) -> str:
        raw = json.dumps(obj, separators=(",", ":")).encode()
        return base64.urlsafe_b64encode(raw).decode().rstrip("=")

    header = b64({"alg": "none", "typ": "JWT"})
    payload = b64(
        {
            "sub": sub,
            "iat": int(iat.timestamp()),
            "exp": int(exp.timestamp()),
        }
    )
    return f"{header}.{payload}.sig"


def test_jwt_claims_unverified_roundtrip() -> None:
    iat = datetime(2026, 11, 18, 5, 54, 57, tzinfo=HCM)
    exp = iat + timedelta(hours=3)
    tok = _jwt(iat=iat, exp=exp)
    claims = jwt_claims_unverified(tok)
    assert int(claims["iat"]) == int(iat.timestamp())
    assert int(claims["exp"]) == int(exp.timestamp())


def test_resolve_expires_at_mismatch_uses_earlier() -> None:
    now = datetime(2026, 11, 18, 5, 54, 57, tzinfo=HCM)
    from_api = now + timedelta(seconds=10800)
    jwt_exp = now + timedelta(hours=6)  # JWT longer by 3h
    expires_at, mismatch = resolve_expires_at(
        now=now, expires_in=10800, jwt_exp=jwt_exp
    )
    assert mismatch is True
    assert expires_at == from_api  # earlier


def test_should_refresh_at_exp_minus_lead() -> None:
    now0 = datetime(2026, 11, 18, 5, 54, 57, tzinfo=HCM)
    lead = timedelta(minutes=15)
    expires_at = now0 + timedelta(seconds=10800)  # 08:54:57
    sess = ProviderSession(
        access_token="t",
        expires_at=expires_at,
        refresh_lead=lead,
        device_id="dev",
    )
    # just before lead window
    assert sess.should_refresh_at(expires_at - lead - timedelta(seconds=1)) is False
    # at exp − lead
    assert sess.should_refresh_at(expires_at - lead) is True
    # after expiry
    assert sess.is_expired_at(expires_at + timedelta(seconds=1)) is True


@pytest.mark.asyncio
async def test_proactive_refresh_at_lead_then_again_after_reconnect() -> None:
    """Watcher-style refresh at lead; ensure_fresh after reconnect still refreshes next cycle."""
    t0 = datetime(2026, 11, 18, 5, 54, 57, tzinfo=HCM)
    lead = timedelta(seconds=900)
    sess = ProviderSession(
        access_token="tok0",
        expires_at=t0 + timedelta(seconds=10800),
        refresh_lead=lead,
        device_id="dev",
        expires_in=10800,
    )
    assert sess.should_refresh_at(t0 + timedelta(seconds=10800) - lead)

    rest = MagicMock()
    rest.token = "tok0"
    stream = MagicMock()
    stream.next_handshake_token = None
    writer = MagicMock()
    writer.next_seq = MagicMock(return_value=1)
    writer.write = MagicMock()

    login_calls: list[str] = []

    async def login_fn(**kwargs: object) -> ProviderSession:
        n = len(login_calls)
        login_calls.append(f"login{n}")
        # each login advances expiry by 3h from a fake 'now' encoded via call count
        base = t0 + timedelta(hours=3 * n)
        return ProviderSession(
            access_token=f"tok{n + 1}",
            expires_at=base + timedelta(seconds=10800),
            refresh_lead=lead,
            device_id="dev",
            expires_in=10800,
            iat=base,
            exp=base + timedelta(seconds=10800),
        )

    # First proactive refresh
    sess = await apply_token_refresh(
        session=sess,
        rest=rest,
        stream=stream,
        writer=writer,
        conn_id="c1",
        login_fn=login_fn,
        auth_kwargs={},
        reason="proactive",
    )
    assert sess.access_token == "tok1"
    assert rest.token == "tok1"
    assert login_calls == ["login0"]

    # Simulate disconnect; reconnect while still fresh → no login
    mid = sess.expires_at - lead - timedelta(minutes=30)
    out = await ensure_fresh_session(
        session=sess,
        rest=rest,
        stream=stream,
        writer=writer,
        conn_id="c2",
        login_fn=login_fn,
        auth_kwargs={},
        handshake_rejected=False,
        dq=MagicMock(),
        now=mid,
    )
    assert out.access_token == "tok1"
    assert len(login_calls) == 1

    # Later, past lead again → reconnect path logs in
    late = out.expires_at - lead + timedelta(seconds=1)
    out2 = await ensure_fresh_session(
        session=out,
        rest=rest,
        stream=stream,
        writer=writer,
        conn_id="c3",
        login_fn=login_fn,
        auth_kwargs={},
        handshake_rejected=False,
        dq=MagicMock(),
        now=late,
    )
    assert out2.access_token == "tok2"
    assert len(login_calls) == 2


@pytest.mark.asyncio
async def test_reconnect_after_expiry_logs_in_first() -> None:
    t0 = datetime(2026, 11, 18, 5, 54, 57, tzinfo=HCM)
    sess = ProviderSession(
        access_token="stale",
        expires_at=t0 + timedelta(hours=3),
        refresh_lead=timedelta(minutes=15),
        device_id="dev",
    )
    after = sess.expires_at + timedelta(hours=1)  # fully expired
    rest = MagicMock()
    rest.token = "stale"
    stream = MagicMock()
    stream.next_handshake_token = None
    writer = MagicMock()
    writer.next_seq = MagicMock(return_value=1)
    writer.write = MagicMock()

    fresh = ProviderSession(
        access_token="fresh",
        expires_at=after + timedelta(hours=3),
        refresh_lead=timedelta(minutes=15),
        device_id="dev",
        expires_in=10800,
        iat=after,
        exp=after + timedelta(hours=3),
    )
    login_fn = AsyncMock(return_value=fresh)
    out = await ensure_fresh_session(
        session=sess,
        rest=rest,
        stream=stream,
        writer=writer,
        conn_id="c9",
        login_fn=login_fn,
        auth_kwargs={},
        handshake_rejected=False,
        dq=MagicMock(),
        now=after,
    )
    assert out.access_token == "fresh"
    login_fn.assert_awaited()
    assert stream.next_handshake_token == "fresh"
    # _conn token_refresh written
    assert writer.write.called
