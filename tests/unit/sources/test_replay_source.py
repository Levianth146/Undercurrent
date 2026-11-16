"""ReplaySource yields bronze records in (recv_ts, seq) order."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from undercurrent.sources.replay import ReplaySource
from undercurrent.store.bronze_reader import BronzeRecord


def _rec(ts: datetime, seq: int, topic: str = "type-2") -> BronzeRecord:
    return BronzeRecord(
        path=Path("x"),
        recv_ts=ts,
        seq=seq,
        topic=topic,
        provider="NEO",
        payload={"x": 1},
        raw_line=b"{}",
    )


@pytest.mark.asyncio
async def test_replay_source_wraps_merged_order(monkeypatch: pytest.MonkeyPatch) -> None:
    t0 = datetime(2026, 11, 16, 2, 15, 0, tzinfo=UTC)
    t1 = datetime(2026, 11, 16, 2, 15, 1, tzinfo=UTC)
    ordered = [_rec(t0, 1), _rec(t0, 2), _rec(t1, 1)]

    def fake_merged(*_a: object, **_k: object):
        yield from ordered

    monkeypatch.setattr(
        "undercurrent.sources.replay.iter_bronze_merged",
        fake_merged,
    )
    src = ReplaySource(bronze_root=Path("/tmp"), session_date="2026-11-16")
    out = [r async for r in src.events()]
    assert [(r.recv_ts, r.seq) for r in out] == [(t0, 1), (t0, 2), (t1, 1)]
