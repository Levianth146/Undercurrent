"""API key + bind guard unit tests."""

from __future__ import annotations

import pytest
from fastapi import HTTPException

from undercurrent.api.security import assert_bind_allowed, is_loopback_host, require_api_key
from undercurrent.common.settings import Settings


def test_loopback_hosts() -> None:
    assert is_loopback_host("127.0.0.1")
    assert is_loopback_host("localhost")
    assert not is_loopback_host("0.0.0.0")
    assert not is_loopback_host("192.168.1.1")


def test_bind_refuses_nonlocal_without_key() -> None:
    s = Settings(uc_api_host="0.0.0.0", uc_api_key="")
    with pytest.raises(RuntimeError, match="non-local"):
        assert_bind_allowed(s)


def test_bind_allows_nonlocal_with_key() -> None:
    s = Settings(uc_api_host="0.0.0.0", uc_api_key="secret")
    assert_bind_allowed(s)


@pytest.mark.asyncio
async def test_api_key_required_when_set(monkeypatch: pytest.MonkeyPatch) -> None:
    from undercurrent.api import security as sec

    monkeypatch.setattr(sec, "get_settings", lambda: Settings(uc_api_key="secret"))
    with pytest.raises(HTTPException) as ei:
        await require_api_key(None)
    assert ei.value.status_code == 401
    await require_api_key("secret")


@pytest.mark.asyncio
async def test_api_key_optional_when_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    from undercurrent.api import security as sec

    monkeypatch.setattr(sec, "get_settings", lambda: Settings(uc_api_key=""))
    await require_api_key(None)
