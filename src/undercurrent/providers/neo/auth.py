"""NEO JWT login — token in memory only; never log the token."""

from __future__ import annotations

import base64
import json
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

import httpx

from undercurrent.common.clock import HCM
from undercurrent.providers.neo.schemas import AuthEnvelope

log = logging.getLogger("undercurrent.neo.auth")

# Emit AUTH_EXPIRY_MISMATCH when |JWT exp − (now+expires_in)| exceeds this.
EXPIRY_MISMATCH_TOLERANCE = timedelta(minutes=5)


@dataclass
class ProviderSession:
    access_token: str
    expires_at: datetime
    refresh_lead: timedelta
    device_id: str
    iat: datetime | None = None
    exp: datetime | None = None
    expires_in: int | None = None

    def refresh_deadline_at(self) -> datetime:
        """Session-aware re-login time (may be earlier than ``expires_at − lead``)."""
        from undercurrent.providers.neo.token_schedule import plan_token_refresh

        return plan_token_refresh(self.expires_at, self.refresh_lead).at

    def refresh_schedule_reason(self) -> str | None:
        """``pre_session`` / ``margin`` when pulled early; else ``None`` (natural)."""
        from undercurrent.providers.neo.token_schedule import plan_token_refresh

        return plan_token_refresh(self.expires_at, self.refresh_lead).reason

    def should_refresh_at(self, now: datetime) -> bool:
        """True when ``now`` is at/after the session-aware refresh deadline."""
        if now.tzinfo is None:
            now = now.replace(tzinfo=HCM)
        return now >= self.refresh_deadline_at()

    @property
    def should_refresh(self) -> bool:
        return self.should_refresh_at(datetime.now(tz=HCM))

    def is_expired_at(self, now: datetime) -> bool:
        if now.tzinfo is None:
            now = now.replace(tzinfo=HCM)
        exp = self.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=HCM)
        return now >= exp


def jwt_claims_unverified(token: str) -> dict[str, Any]:
    """Decode JWT payload without verifying signature (iat/exp logging only)."""
    try:
        parts = token.split(".")
        if len(parts) < 2:
            return {}
        payload = parts[1]
        pad = "=" * (-len(payload) % 4)
        raw = base64.urlsafe_b64decode(payload + pad)
        obj = json.loads(raw.decode("utf-8"))
        return obj if isinstance(obj, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def _ts_from_claim(claims: dict[str, Any], key: str) -> datetime | None:
    val = claims.get(key)
    if val is None:
        return None
    try:
        return datetime.fromtimestamp(float(val), tz=HCM)
    except (TypeError, ValueError, OSError):
        return None


def resolve_expires_at(
    *,
    now: datetime,
    expires_in: int,
    jwt_exp: datetime | None,
) -> tuple[datetime, bool]:
    """Return (expires_at, mismatch).

    mismatch=True when JWT exp and now+expires_in differ by > 5 min; then use the earlier.
    """
    from_api = now + timedelta(seconds=int(expires_in))
    if jwt_exp is None:
        return from_api, False
    delta = abs((jwt_exp - from_api).total_seconds())
    if delta > EXPIRY_MISMATCH_TOLERANCE.total_seconds():
        return min(jwt_exp, from_api), True
    return from_api, False


async def login(
    *,
    auth_url: str,
    username: str,
    password: str,
    device_id: str,
    refresh_lead_sec: int = 900,
    client: httpx.AsyncClient | None = None,
    now: datetime | None = None,
    on_expiry_mismatch: Any | None = None,
) -> ProviderSession:
    """Obtain JWT. Logs iat/exp/expires_in (never the token). Optional mismatch callback."""
    if not username or not password:
        raise ValueError("NEO_USERNAME and NEO_PASSWORD are required")
    own = client is None
    client = client or httpx.AsyncClient(timeout=30.0)
    try:
        r = await client.post(auth_url, json={"username": username, "password": password})
        body = r.json()
        env = AuthEnvelope.model_validate(body)
        if env.status != 1 or not env.data:
            raise RuntimeError(
                f"login failed: HTTP {r.status_code} code={env.code} msg={env.message}"
            )
        expires_in = int(env.data.expires_in)
        token = env.data.access_token
        claims = jwt_claims_unverified(token)
        iat = _ts_from_claim(claims, "iat")
        exp = _ts_from_claim(claims, "exp")
        clock = now if now is not None else datetime.now(tz=HCM)
        if clock.tzinfo is None:
            clock = clock.replace(tzinfo=HCM)
        expires_at, mismatch = resolve_expires_at(
            now=clock, expires_in=expires_in, jwt_exp=exp
        )
        log.info(
            "neo_login_ok iat=%s exp=%s expires_in=%s expires_at=%s mismatch=%s",
            iat.isoformat() if iat else None,
            exp.isoformat() if exp else None,
            expires_in,
            expires_at.isoformat(),
            mismatch,
        )
        if mismatch and on_expiry_mismatch is not None:
            on_expiry_mismatch(
                {
                    "iat": iat.isoformat() if iat else None,
                    "exp": exp.isoformat() if exp else None,
                    "expires_in": expires_in,
                    "expires_at": expires_at.isoformat(),
                    "from_api": (clock + timedelta(seconds=expires_in)).isoformat(),
                }
            )
        session = ProviderSession(
            access_token=token,
            expires_at=expires_at,
            refresh_lead=timedelta(seconds=refresh_lead_sec),
            device_id=device_id,
            iat=iat,
            exp=exp,
            expires_in=expires_in,
        )
        from undercurrent.providers.neo.token_schedule import plan_token_refresh

        sched = plan_token_refresh(session.expires_at, session.refresh_lead)
        if sched.reason is not None:
            log.info(
                "neo_refresh_scheduled at=%s reason=%s natural_at=%s",
                sched.at.isoformat(),
                sched.reason,
                sched.natural_at.isoformat(),
            )
        return session
    finally:
        if own:
            await client.aclose()
