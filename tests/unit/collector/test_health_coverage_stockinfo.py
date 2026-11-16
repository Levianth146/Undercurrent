from __future__ import annotations

from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import pytest

from undercurrent.collector.coverage import CoverageTracker
from undercurrent.collector.health import RollingMsgRate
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
    app.msg_rate = RollingMsgRate(window_sec=60.0)
    app.auth_ok = True
    app.streaming = True

    fixed = datetime(2026, 11, 16, 9, 5, tzinfo=HCM)
    with patch("undercurrent.collector.main.now_hcm", return_value=fixed):
        await app._on_frame(
            WsFrame(kind="binary", data=encode_test_frame(STOCK_INFO, "HPG")),
            "c1",
        )
        await app._on_frame(
            WsFrame(kind="binary", data=encode_test_frame(0x02, "VNINDEX")),
            "c1",
        )
        await app._on_frame(WsFrame(kind="text", data='{"ping":1}'), "c1")
        rate = app.msg_rate.rate_per_min(fixed)

    assert abs(rate - 3.0) < 1e-6
    assert app.coverage.seen_equity_keys == {"HPG"}
    pct = app.coverage.equity_coverage_pct()
    assert abs(pct - 100.0 / 3) < 1e-6

    app._publish_health()
    snap = app.health.path.read_text(encoding="utf-8")
    assert "msg_per_min" in snap
    assert '"equity_coverage_pct"' in snap


def test_rolling_msg_rate_silence_then_burst() -> None:
    """0 frames for 10 min then 600 frames in 60 s → ~600/min (not diluted by uptime)."""
    rate = RollingMsgRate(window_sec=60.0)
    # Silence: only query rate after 10 minutes with no notes
    after_silence = datetime(2026, 11, 16, 9, 10, tzinfo=HCM)
    assert rate.rate_per_min(after_silence) == 0.0

    # 600 frames evenly across the next 60 s
    burst_start = after_silence
    for i in range(600):
        ts = datetime.fromtimestamp(
            burst_start.timestamp() + i * (60.0 / 600),
            tz=HCM,
        )
        rate.note(ts)
    end = datetime.fromtimestamp(burst_start.timestamp() + 60.0, tz=HCM)
    rpm = rate.rate_per_min(end)
    assert abs(rpm - 600.0) < 1.0
