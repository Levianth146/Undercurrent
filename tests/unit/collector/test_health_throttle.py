from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from undercurrent.collector.health import CollectorHealthSnapshot, HealthPublisher

HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def test_health_throttle_max_one_per_second(tmp_path: Path) -> None:
    path = tmp_path / "h.json"
    pub = HealthPublisher(path, min_interval_sec=1.0)
    t0 = datetime(2026, 11, 17, 10, 0, 0, tzinfo=HCM)
    snap = CollectorHealthSnapshot(
        ts=t0,
        auth_ok=True,
        streaming=True,
        last_recv_ts=t0,
        msg_per_min=1,
        equity_coverage_pct=100,
        futures_path="stream",
        last_dq_codes=[],
    )
    assert pub.maybe_write(snap, now=t0) is True
    assert pub.maybe_write(snap, now=t0 + timedelta(milliseconds=200)) is False
    assert pub.maybe_write(snap, now=t0 + timedelta(seconds=1.1)) is True
