"""book_inspect window rendering smoke + report fallback."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from undercurrent.analytics.book_inspect import (
    _load_event_from_report,
    inspect_event,
    render_snapshot_table,
)


def test_inspect_event_window_table() -> None:
    t0 = datetime(2026, 11, 16, 3, 0, 0, tzinfo=UTC)
    t1 = t0 + timedelta(seconds=2)
    event = {
        "event_id": 1,
        "details": {"t0": t0.isoformat(), "t1": t1.isoformat()},
        "ts": t1,
    }
    snaps = [
        {
            "ts": t0 - timedelta(seconds=1),
            "bid_px_1": 100,
            "bid_qty_1": 10,
            "ask_px_1": 101,
            "ask_qty_1": 12,
            "cum_vol": 1000,
            "last_px": 100.5,
            "bronze_ref": "f:1",
        },
        {
            "ts": t0 + timedelta(seconds=1),
            "bid_px_1": 100,
            "bid_qty_1": 2,
            "ask_px_1": 101,
            "ask_qty_1": 12,
            "cum_vol": 1000,
            "last_px": 100.5,
            "bronze_ref": "f:2",
        },
    ]
    md = inspect_event(event=event, snapshots=snaps, pad_sec=5.0)
    assert "time_hcm" in md
    assert "100×10" in md or "100" in md
    assert render_snapshot_table(snaps).startswith("| time_hcm")


def test_load_event_from_report_json(tmp_path: Path) -> None:
    payload = {
        "pulls": [
            {
                "event_id": 222,
                "symbol": "FPT",
                "kind": "PULL",
                "side": "ASK",
                "details": {"t0": "2026-11-16T09:19:39+07:00", "t1": "2026-11-16T09:20:29+07:00"},
            }
        ]
    }
    (tmp_path / "2026-11-16.json").write_text(json.dumps(payload), encoding="utf-8")
    ev = _load_event_from_report("2026-11-16", 222, report_dir=tmp_path)
    assert ev is not None
    assert ev["symbol"] == "FPT"
    assert _load_event_from_report("2026-11-16", 999, report_dir=tmp_path) is None
