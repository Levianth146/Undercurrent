from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from undercurrent.store.bronze_reader import BronzeRecord


def test_sort_key_recv_ts_seq() -> None:
    t0 = datetime(2026, 11, 16, 2, 0, tzinfo=UTC)
    t1 = datetime(2026, 11, 16, 2, 1, tzinfo=UTC)
    rows = [
        BronzeRecord(Path("b"), t1, 1, "stockInfo", "NEO", b"", b"{}"),
        BronzeRecord(Path("a"), t0, 9, "stockInfo", "NEO", b"", b"{}"),
        BronzeRecord(Path("a"), t0, 2, "stockInfo", "NEO", b"", b"{}"),
    ]
    rows.sort(key=lambda r: (r.recv_ts, r.seq))
    assert [r.seq for r in rows] == [2, 9, 1]
