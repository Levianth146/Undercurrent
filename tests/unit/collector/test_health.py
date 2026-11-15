from datetime import datetime, timedelta

from undercurrent.collector.health import (
    CollectorHealthSnapshot,
    evaluate_exit_code,
    read_health,
    write_health,
)
from undercurrent.common.clock import HCM


def test_health_ok_during_cont(tmp_path) -> None:
    now = datetime(2026, 11, 17, 10, 5, tzinfo=HCM)
    snap = CollectorHealthSnapshot(
        ts=now,
        auth_ok=True,
        streaming=True,
        last_recv_ts=now - timedelta(seconds=1),
        msg_per_min=100,
        equity_coverage_pct=100.0,
        futures_path="stream",
        last_dq_codes=[],
    )
    path = tmp_path / "health.json"
    write_health(path, snap)
    loaded = read_health(path)
    assert loaded is not None
    assert "access_token" not in loaded
    assert evaluate_exit_code(loaded, cont=True, now=now) == 0


def test_health_fails_on_stall() -> None:
    now = datetime(2026, 11, 17, 10, 5, tzinfo=HCM)
    snap = CollectorHealthSnapshot(
        ts=now,
        auth_ok=True,
        streaming=True,
        last_recv_ts=now - timedelta(seconds=120),
        msg_per_min=0,
        equity_coverage_pct=100.0,
        futures_path="stream",
        last_dq_codes=[],
    )
    assert evaluate_exit_code(snap.to_dict(), cont=True, stall_threshold_sec=60, now=now) == 1


def test_health_fails_low_coverage() -> None:
    now = datetime(2026, 11, 17, 10, 5, tzinfo=HCM)
    snap = CollectorHealthSnapshot(
        ts=now,
        auth_ok=True,
        streaming=True,
        last_recv_ts=now,
        msg_per_min=10,
        equity_coverage_pct=80.0,
        futures_path="unknown",
        last_dq_codes=["SUB_MISSING"],
    )
    assert evaluate_exit_code(snap.to_dict(), cont=True, now=now) == 1
