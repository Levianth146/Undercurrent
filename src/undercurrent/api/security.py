"""API key dependency and non-local bind guard."""

from __future__ import annotations

import ipaddress
from typing import Annotated

from fastapi import Header, HTTPException, status

from undercurrent.common.settings import Settings, get_settings


def is_loopback_host(host: str) -> bool:
    h = host.strip().lower()
    if h in {"localhost", "127.0.0.1", "::1"}:
        return True
    try:
        return ipaddress.ip_address(h).is_loopback
    except ValueError:
        return False


def assert_bind_allowed(settings: Settings | None = None) -> None:
    """Refuse start when listening outside loopback without UC_API_KEY."""
    s = settings or get_settings()
    if not is_loopback_host(s.uc_api_host) and not s.uc_api_key:
        raise RuntimeError(
            f"UC_API_HOST={s.uc_api_host!r} is non-local but UC_API_KEY is empty; "
            "configure a key before binding outside 127.0.0.1"
        )


async def require_api_key(
    x_api_key: Annotated[str | None, Header(alias="X-API-Key")] = None,
) -> None:
    """When UC_API_KEY is set, every request must present a matching X-API-Key."""
    expected = get_settings().uc_api_key
    if not expected:
        return
    if not x_api_key or x_api_key != expected:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API key",
        )


async def require_owner_api_key(
    x_api_key: Annotated[str | None, Header(alias="X-API-Key")] = None,
) -> None:
    """Owner-only mutations (cancel). Requires UC_API_KEY to be configured and match.

    Unlike ``require_api_key``, an empty configured key is refused (401) so cancel
    cannot run open on loopback by accident.
    """
    expected = get_settings().uc_api_key
    if not expected:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Owner API key not configured (UC_API_KEY)",
        )
    if not x_api_key or x_api_key != expected:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API key",
        )
