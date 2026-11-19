"""Accepted-cache builder stays O(1) in frames (peak RSS budget)."""

from __future__ import annotations

import itertools
from pathlib import Path

import pytest

from undercurrent.store.accepted_cache import (
    PEAK_RSS_BUDGET_MB,
    iter_accepted_snapshots,
    peak_rss_mb,
    write_accepted_cache_from_bronze,
)
from undercurrent.store.bronze_reader import BronzeRecord, iter_bronze_merged

FIXTURE = Path("tests/fixtures/neo/bronze_slice_2026-11-16")
SESSION = "2026-11-16"


def _repeat_records(n: int) -> list[BronzeRecord]:
    base = list(iter_bronze_merged(FIXTURE, SESSION, provider="NEO"))
    assert base, "fixture slice empty"
    out: list[BronzeRecord] = []
    for rep in range(n):
        for rec in base:
            # Unique seq so DQ duplicate/stale filters do not collapse the stream.
            out.append(
                BronzeRecord(
                    path=rec.path,
                    recv_ts=rec.recv_ts,
                    seq=rec.seq + rep * 10_000_000,
                    topic=rec.topic,
                    provider=rec.provider,
                    payload=rec.payload,
                    raw_line=rec.raw_line,
                    encoding=rec.encoding,
                    key=rec.key,
                )
            )
    return out


@pytest.mark.skipif(not FIXTURE.is_dir(), reason="bronze slice fixture missing")
def test_cache_builder_peak_rss_o1_under_budget(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Fixture ×N write: peak RSS stays under 1.5 GB and does not scale with N."""
    import undercurrent.store.accepted_cache as ac

    monkeypatch.setattr(ac, "CACHE_ROOT", tmp_path / "accepted")

    def _build(reps: int) -> float:
        recs = _repeat_records(reps)
        # Small row groups to exercise flush path without huge batches.
        write_accepted_cache_from_bronze(
            FIXTURE,
            SESSION,
            records=iter(recs),
            row_group_size=2_000,
        )
        return peak_rss_mb()

    rss_2 = _build(2)
    rss_10 = _build(10)
    assert rss_2 < PEAK_RSS_BUDGET_MB
    assert rss_10 < PEAK_RSS_BUDGET_MB
    # O(1) in frames: 5× more input must not 5× RSS (allow 2× slack for warmup).
    assert rss_10 < max(rss_2 * 2.0, rss_2 + 200.0)

    # Reader must also stream (iter_batches) — just smoke that we can iterate.
    n = sum(1 for _ in itertools.islice(iter_accepted_snapshots(SESSION, batch_size=500), 50))
    assert n == 50
