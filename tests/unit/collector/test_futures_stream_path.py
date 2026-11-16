from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from undercurrent.collector.coverage import CoverageTracker
from undercurrent.collector.dq_sink import DqSink
from undercurrent.collector.main import CollectorApp
from undercurrent.collector.universe import FutureContract, WatchedUniverse
from undercurrent.common.clock import HCM
from undercurrent.common.settings import Settings
from undercurrent.providers.neo.peek import STOCK_INFO, encode_test_frame
from undercurrent.providers.neo.stream import WsFrame


@pytest.mark.asyncio
async def test_futures_on_stockinfo_sets_stream_and_stops_fallback(
    tmp_path: Path,
) -> None:
    settings = Settings()
    settings.bronze_dir = str(tmp_path / "bronze")
    settings.neo_type_ids_config = "configs/neo_type_ids.yaml"
    settings.market_rules_config = "configs/market_rules.yaml"
    settings.collector_health_path = str(tmp_path / "h.json")
    settings.futures_rest_poll_sec = 0.01
    app = CollectorApp(settings)
    app.dq = DqSink()
    fut = "41I1GB000"
    app.universe = WatchedUniverse(
        equities=["HPG"],
        futures=[FutureContract(code=fut, last_trading_date=date(2026, 12, 17))],
    )
    app.coverage = CoverageTracker(window_sec=1)
    app.coverage.expected_equity_keys = {"HPG"}
    app.coverage.expected_futures_keys = {fut}
    now = datetime(2026, 11, 16, 10, 0, tzinfo=HCM)
    app.coverage.reset_window(now - timedelta(seconds=2))  # window expired
    app.coverage.futures_fallback_active = True
    app._force_cont = True
    app.auth_ok = True
    app.streaming = True

    # Futures frame on stockInfo channel
    await app._on_frame(
        WsFrame(kind="binary", data=encode_test_frame(STOCK_INFO, fut)),
        "c1",
    )
    assert fut in app.coverage.seen_futures_keys
    assert app.coverage.futures_fallback_active is False
    assert app.coverage.futures_silent(now, cont=True) is False

    app._publish_health()
    body = app.health.path.read_text(encoding="utf-8")
    assert '"futures_path": "stream"' in body
    assert "FUT_STREAM_MISSING" not in app.dq.recent_codes()
