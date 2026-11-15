"""NEO JWT login — token in memory only; never log the token."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

import httpx

from undercurrent.common.clock import HCM
from undercurrent.providers.neo.schemas import AuthEnvelope


@dataclass
class ProviderSession:
    access_token: str
    expires_at: datetime
    refresh_lead: timedelta
    device_id: str

    @property
    def should_refresh(self) -> bool:
        return datetime.now(tz=HCM) >= (self.expires_at - self.refresh_lead)


async def login(
    *,
    auth_url: str,
    username: str,
    password: str,
    device_id: str,
    refresh_lead_sec: int = 900,
    client: httpx.AsyncClient | None = None,
) -> ProviderSession:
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
        expires_in = env.data.expires_in
        return ProviderSession(
            access_token=env.data.access_token,
            expires_at=datetime.now(tz=HCM) + timedelta(seconds=expires_in),
            refresh_lead=timedelta(seconds=refresh_lead_sec),
            device_id=device_id,
        )
    finally:
        if own:
            await client.aclose()
