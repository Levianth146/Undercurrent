"""F002: rest_snapshot kind futures_oi accepted like futures_fallback for OI."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from undercurrent.dq.state import IngestState
from undercurrent.providers.neo.mapper import apply_rest_snapshot_oi, is_futures_oi_snapshot

HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def _body(oi: int = 32845) -> dict:
    return {
        "data": {
            "content": [
                {"symbol": "41I1GB000", "openInterest": oi},
                {"symbol": "41I1GC000", "openInterest": 100},
            ]
        }
    }


def test_futures_oi_kind_like_fallback() -> None:
    assert is_futures_oi_snapshot({"kind": "futures_oi", "body": {}})
    assert is_futures_oi_snapshot({"kind": "futures_fallback", "body": {}})
    assert not is_futures_oi_snapshot({"kind": "equities", "body": {}})

    ts = datetime(2026, 11, 16, 9, 25, tzinfo=HCM)
    state = IngestState()
    n = apply_rest_snapshot_oi(
        {"kind": "futures_oi", "body": _body(32845)}, recv_ts=ts, state=state
    )
    assert n == 2
    assert state.asof_oi("41I1GB000", ts) == 32845

    state2 = IngestState()
    n2 = apply_rest_snapshot_oi(
        {"kind": "futures_fallback", "body": _body(111)}, recv_ts=ts, state=state2
    )
    assert n2 == 2
    assert state2.asof_oi("41I1GB000", ts) == 111

    state3 = IngestState()
    assert (
        apply_rest_snapshot_oi(
            {"kind": "equities", "body": _body(999)}, recv_ts=ts, state=state3
        )
        == 0
    )
    assert state3.asof_oi("41I1GB000", ts) is None
