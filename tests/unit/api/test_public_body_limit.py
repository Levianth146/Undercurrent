"""PUBLIC_READONLY: request bodies are capped (a tunnel has no 16 KB limit of its own)."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from undercurrent.api.deps import db_conn
from undercurrent.api.main import create_app
from undercurrent.api.public_mode import MAX_BODY_BYTES


def _client(monkeypatch: pytest.MonkeyPatch, *, public: bool = True) -> TestClient:
    for name in (
        "NEO_USERNAME",
        "NEO_PASSWORD",
        "SSI_CLIENT_ID",
        "SSI_API_KEY",
        "SSI_API_SECRET",
        "SSI_PRIVATE_KEY",
        "UC_API_KEY",
        "UC_CORS_ORIGIN",
        "SENTRY_DSN_API",
    ):
        monkeypatch.setenv(name, "")
    monkeypatch.setenv("PUBLIC_READONLY", "true" if public else "false")
    app = create_app()

    def _no_db() -> Iterator[None]:
        yield None

    app.dependency_overrides[db_conn] = _no_db
    return TestClient(app, raise_server_exceptions=False)


def _post(client: TestClient, content: bytes | Iterator[bytes]) -> int:
    headers = {"Content-Type": "application/json"}
    return client.post("/v1/pretrade", content=content, headers=headers).status_code


def test_declared_oversize_body_is_413(monkeypatch: pytest.MonkeyPatch) -> None:
    assert _post(_client(monkeypatch), b" " * (MAX_BODY_BYTES + 1)) == 413


def test_streamed_oversize_body_is_413(monkeypatch: pytest.MonkeyPatch) -> None:
    chunks = iter([b" " * 1024] * (MAX_BODY_BYTES // 1024 + 1))
    assert _post(_client(monkeypatch), chunks) == 413


def test_body_at_the_limit_reaches_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    body = b"{}" + b" " * (MAX_BODY_BYTES - 2)
    assert _post(_client(monkeypatch), body) == 422


def test_streamed_small_body_arrives_whole(monkeypatch: pytest.MonkeyPatch) -> None:
    # A truncated body would be a JSON error at the top level, not a missing field.
    client = _client(monkeypatch)
    r = client.post(
        "/v1/pretrade",
        content=iter([b'{"symbol": "VIC",', b' "side": "BUY"}']),
        headers={"Content-Type": "application/json"},
    )
    assert r.status_code == 422
    assert "json_invalid" not in r.text


def test_local_mode_has_no_body_cap(monkeypatch: pytest.MonkeyPatch) -> None:
    assert _post(_client(monkeypatch, public=False), b" " * (MAX_BODY_BYTES + 1)) != 413
