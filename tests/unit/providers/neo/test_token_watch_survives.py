"""Background token watch never dies; survives streaming=False disconnects."""

from __future__ import annotations

from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch

import pytest

from undercurrent.collector.main import CollectorApp
from undercurrent.common.clock import HCM
from undercurrent.common.settings import Settings
from undercurrent.providers.neo.auth import ProviderSession


@pytest.mark.asyncio
async def test_token_watch_emits_and_retries_on_login_error(tmp_path) -> None:
    settings = Settings(
        bronze_dir=str(tmp_path),
        collector_health_path=str(tmp_path / "h.json"),
        neo_type_ids_config="configs/neo_type_ids.yaml",
        market_rules_config="configs/market_rules.yaml",
        universe_config="configs/universe.yaml",
    )
    app = CollectorApp(settings=settings)
    app.streaming = False  # disconnect state — watcher must still run
    app._token_watch_poll_sec = 0.01
    app.session = ProviderSession(
        access_token="t",
        expires_at=datetime.now(tz=HCM) + timedelta(minutes=5),
        refresh_lead=timedelta(minutes=15),
        device_id="dev",
    )
    rest = MagicMock()
    stream = MagicMock()
    stream.next_handshake_token = None
    app._rest = rest
    app._stream = stream
    app._active_conn_id = "c1"

    calls = {"n": 0}

    async def boom(**kwargs: object) -> ProviderSession:
        calls["n"] += 1
        raise RuntimeError("auth down")

    async def fast_sleep(_sec: float) -> None:
        if calls["n"] >= 1:
            app._stop = True

    with patch("undercurrent.collector.main.login", new=boom):
        with patch("undercurrent.collector.main.asyncio.sleep", new=fast_sleep):
            await app._token_refresh_watch()

    assert calls["n"] >= 1
    assert any(i.code == "AUTH_REFRESH_FAILED" for i in app.dq.issues)


@pytest.mark.asyncio
async def test_token_watch_ignores_streaming_false(tmp_path) -> None:
    """Watcher must refresh even when streaming is False (transient disconnect)."""
    settings = Settings(
        bronze_dir=str(tmp_path),
        collector_health_path=str(tmp_path / "h.json"),
        neo_type_ids_config="configs/neo_type_ids.yaml",
        market_rules_config="configs/market_rules.yaml",
        universe_config="configs/universe.yaml",
    )
    app = CollectorApp(settings=settings)
    app.streaming = False
    app._token_watch_poll_sec = 0.01
    app.session = ProviderSession(
        access_token="old",
        expires_at=datetime.now(tz=HCM) - timedelta(minutes=1),
        refresh_lead=timedelta(minutes=15),
        device_id="dev",
    )
    rest = MagicMock()
    rest.token = "old"
    stream = MagicMock()
    stream.next_handshake_token = None
    app._rest = rest
    app._stream = stream

    new = ProviderSession(
        access_token="new",
        expires_at=datetime.now(tz=HCM) + timedelta(hours=3),
        refresh_lead=timedelta(minutes=15),
        device_id="dev",
        expires_in=10800,
    )

    async def ok_login(**kwargs: object) -> ProviderSession:
        app._stop = True
        return new

    with patch("undercurrent.collector.main.login", new=ok_login):
        await app._token_refresh_watch()

    assert app.session is not None
    assert app.session.access_token == "new"
    assert rest.token == "new"
