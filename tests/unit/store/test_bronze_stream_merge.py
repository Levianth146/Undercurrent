"""Review fix #2: streaming k-way merge + per-file monotonic check."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from undercurrent.store.bronze_reader import iter_bronze_merged
from undercurrent.store.ingest import BATCH_SIZE


def test_heapq_merge_orders_across_files(tmp_path: Path) -> None:
    day = tmp_path / "2026-11-16" / "NEO"
    day.mkdir(parents=True)
    t0 = datetime(2026, 11, 16, 2, 0, 0, tzinfo=UTC)
    t1 = datetime(2026, 11, 16, 2, 0, 1, tzinfo=UTC)
    # File A: seq 1 then 3 (monotonic)
    (day / "a.jsonl").write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "recv_ts": t0.isoformat(),
                        "seq": 1,
                        "topic": "stockInfo",
                        "provider": "NEO",
                        "payload_b64": "",
                        "encoding": "b64",
                    }
                ),
                json.dumps(
                    {
                        "recv_ts": t1.isoformat(),
                        "seq": 3,
                        "topic": "stockInfo",
                        "provider": "NEO",
                        "payload_b64": "",
                        "encoding": "b64",
                    }
                ),
            ]
        )
        + "\n"
    )
    # File B: seq 2 between them
    (day / "b.jsonl").write_text(
        json.dumps(
            {
                "recv_ts": t0.isoformat(),
                "seq": 2,
                "topic": "stockInfo",
                "provider": "NEO",
                "payload_b64": "",
                "encoding": "b64",
            }
        )
        + "\n"
    )
    # File C: out of order within file → sorted locally
    (day / "c.jsonl").write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "recv_ts": t1.isoformat(),
                        "seq": 9,
                        "topic": "stockInfo",
                        "provider": "NEO",
                        "payload_b64": "",
                        "encoding": "b64",
                    }
                ),
                json.dumps(
                    {
                        "recv_ts": t1.isoformat(),
                        "seq": 8,
                        "topic": "stockInfo",
                        "provider": "NEO",
                        "payload_b64": "",
                        "encoding": "b64",
                    }
                ),
            ]
        )
        + "\n"
    )
    seqs = [r.seq for r in iter_bronze_merged(tmp_path, "2026-11-16")]
    assert seqs == [1, 2, 3, 8, 9]
    assert BATCH_SIZE == 5000
