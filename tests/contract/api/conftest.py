"""ASGI client for F008 contract tests."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from undercurrent.api.main import create_app


@pytest.fixture
def api_app(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("UC_API_HOST", "127.0.0.1")
    monkeypatch.setenv("UC_API_KEY", "")
    from undercurrent.common import settings as settings_mod
    from undercurrent.common.settings import Settings

    monkeypatch.setattr(
        settings_mod,
        "get_settings",
        lambda: Settings(uc_api_host="127.0.0.1", uc_api_key="", uc_cors_origin=""),
    )
    return create_app()


@pytest.fixture
async def api_client(api_app):
    transport = ASGITransport(app=api_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
