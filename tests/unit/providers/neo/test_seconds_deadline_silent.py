"""--seconds must exit even when the stream goes silent after one frame."""

from __future__ import annotations

import asyncio
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from undercurrent.collector.health import read_health
from undercurrent.collector.main import CollectorApp
from undercurrent.collector.universe import FutureContract, WatchedUniverse
from undercurrent.common.clock import HCM
from undercurrent.common.settings import Settings
from undercurrent.providers.neo.auth import ProviderSession
from undercurrent.providers.neo.peek import STOCK_INFO, encode_test_frame
from undercurrent.providers.neo.stream import NeoStreamClient


@pytest.mark.asyncio
async def test_seconds_exits_when_stream_silent_and_health_updates(tmp_path: Path) -> None:
    health_path = tmp_path / "h.json"
    settings = Settings(
        bronze_dir=str(tmp_path / "bronze"),
        collector_health_path=str(health_path),
        neo_type_ids_config="configs/neo_type_ids.yaml",
        market_rules_config="configs/market_rules.yaml",
        universe_config="configs/universe.yaml",
        neo_username="u",
        neo_password="p",
    )
    app = CollectorApp(settings=settings)
    app.auth_ok = True
    app.session = ProviderSession(
        access_token="tok",
        expires_at=datetime.now(tz=HCM) + timedelta(hours=3),
        refresh_lead=timedelta(minutes=15),
        device_id="dev",
    )
    app.universe = WatchedUniverse(
        equities=["HPG"],
        futures=[FutureContract("41I1GB000", date(2026, 12, 17))],
    )
    app.coverage.expected_equity_keys = {"HPG"}
    app.coverage.expected_futures_keys = {"41I1GB000"}
    app._force_cont = False  # avoid SUB_MISSING noise during silence

    class OneThenSilentWS:
        def __init__(self) -> None:
            self._n = 0
            self._closed = asyncio.Event()

        def __aiter__(self) -> Any:
            return self

        async def __anext__(self) -> bytes:
            self._n += 1
            if self._n == 1:
                return encode_test_frame(STOCK_INFO, "HPG")
            await self._closed.wait()
            raise StopAsyncIteration

        async def send(self, msg: str) -> None:
            return None

        async def close(self) -> None:
            self._closed.set()

    async def fake_connect(*a: Any, **k: Any) -> OneThenSilentWS:
        return OneThenSilentWS()

    rest = MagicMock()
    rest.token = "tok"
    rest.stock_detail = AsyncMock(return_value={"status": 1, "data": {"content": []}})
    rest.fu_stock_detail = AsyncMock(return_value={"status": 1, "data": {"content": []}})
    rest.aclose = AsyncMock()
    stream = NeoStreamClient(
        host="ws.test",
        path="/ws",
        device_id="dev",
        origin="https://test",
        batch_size=50,
    )
    app._rest = rest
    app._stream = stream

    t0 = time.monotonic()
    with patch("undercurrent.providers.neo.stream.websockets.connect", new=fake_connect):
        with patch.object(NeoStreamClient, "sleep_backoff", new=AsyncMock()):
            await app._stream_loop(rest, stream, seconds=2.0)
    elapsed = time.monotonic() - t0

    assert elapsed < 3.0, f"took {elapsed:.2f}s, expected <3s with --seconds 2"
    assert health_path.exists()
    snap = read_health(health_path)
    assert snap is not None
    assert snap.get("auth_ok") is True
    # ticker (or frame path) must have written a recent ts
    assert "ts" in snap
