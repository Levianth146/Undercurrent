"""Clean end of frames() is treated as disconnect → backoff → reconnect path."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from undercurrent.collector.bronze_writer import read_bronze_file
from undercurrent.collector.main import CollectorApp
from undercurrent.collector.universe import FutureContract, WatchedUniverse
from undercurrent.common.clock import HCM
from undercurrent.common.settings import Settings
from undercurrent.providers.neo.auth import ProviderSession
from undercurrent.providers.neo.stream import NeoStreamClient


@pytest.mark.asyncio
async def test_clean_frames_end_records_disconnect(tmp_path) -> None:
    settings = Settings(
        bronze_dir=str(tmp_path),
        collector_health_path=str(tmp_path / "h.json"),
        neo_type_ids_config="configs/neo_type_ids.yaml",
        market_rules_config="configs/market_rules.yaml",
        universe_config="configs/universe.yaml",
        neo_username="u",
        neo_password="p",
    )
    app = CollectorApp(settings=settings)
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

    class CleanWS:
        def __aiter__(self) -> Any:
            return self

        async def __anext__(self) -> bytes:
            raise StopAsyncIteration

        async def send(self, msg: str) -> None:
            return None

        async def close(self) -> None:
            return None

    connects = {"n": 0}

    async def fake_connect(*a: Any, **k: Any) -> CleanWS:
        connects["n"] += 1
        return CleanWS()

    async def backoff_then_exit(_self: NeoStreamClient, _attempt: int) -> None:
        # After first clean-close disconnect path, stop the infinite loop.
        raise SystemExit(0)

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

    with patch("undercurrent.providers.neo.stream.websockets.connect", new=fake_connect):
        with patch.object(NeoStreamClient, "sleep_backoff", new=backoff_then_exit):
            with pytest.raises(SystemExit):
                await app._stream_loop(rest, stream, seconds=None)

    assert app._disconnect_started is not None
    files = list(tmp_path.rglob("_conn-*.jsonl.zst"))  # noqa: ASYNC240
    assert files
    rows: list[dict] = []
    for f in files:
        rows.extend(read_bronze_file(f))
    disconnects = [
        r for r in rows if (r.get("payload_json") or {}).get("event") == "disconnect"
    ]
    assert disconnects
    assert disconnects[0]["payload_json"]["detail"].get("clean") is True
