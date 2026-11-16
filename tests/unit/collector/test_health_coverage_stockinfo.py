from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pytest

from undercurrent.collector.coverage import CoverageTracker
from undercurrent.collector.main import CollectorApp
from undercurrent.collector.universe import WatchedUniverse
from undercurrent.common.clock import HCM
from undercurrent.common.settings import Settings
from undercurrent.providers.neo.peek import STOCK_INFO, encode_test_frame
from undercurrent.providers.neo.stream import WsFrame


@pytest.mark.asyncio
async def test_msg_per_min_counts_all_frames_and_coverage_stockinfo_only(
    tmp_path: Path,
) -> None:
    settings = Settings()
    settings.bronze_dir = str(tmp_path / "bronze")
    settings.neo_type_ids_config = "configs/neo_type_ids.yaml"
    settings.market_rules_config = "configs/market_rules.yaml"
    settings.collector_health_path = str(tmp_path / "h.json")
    app = CollectorApp(settings)
    app.universe = WatchedUniverse(equities=["HPG", "SSI", "FPT"])
    app.coverage = CoverageTracker(window_sec=60)
    app.coverage.expected_equity_keys = {"HPG", "SSI", "FPT"}
    app.coverage.reset_window(datetime(2026, 11, 16, 9, 0, tzinfo=HCM))
    app.msg_window_start = datetime(2026, 11, 16, 9, 0, tzinfo=HCM)
    app.msg_count = 0
    app.auth_ok = True
    app.streaming = True

    # stockInfo for HPG
    await app._on_frame(
        WsFrame(kind="binary", data=encode_test_frame(STOCK_INFO, "HPG")),
        "c1",
    )
    # marketInfo should count toward msg_per_min but NOT equity coverage
    await app._on_frame(
        WsFrame(kind="binary", data=encode_test_frame(0x02, "2026-11-16")),
        "c1",
    )
    # text frame also counts
    await app._on_frame(WsFrame(kind="text", data='{"ping":1}'), "c1")

    assert app.msg_count == 3
    assert app.coverage.seen_equity_keys == {"HPG"}
    pct = app.coverage.equity_coverage_pct()
    assert abs(pct - 100.0 / 3) < 1e-6

    app._publish_health()
    snap = app.health.path.read_text(encoding="utf-8")
    assert "msg_per_min" in snap
    assert '"equity_coverage_pct"' in snap
