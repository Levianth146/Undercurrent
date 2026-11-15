from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pytest

from undercurrent.collector import ssi_backfill as backfill
from undercurrent.collector.bronze_models import BronzeFrameRecord
from undercurrent.collector.bronze_writer import BronzeWriter
from undercurrent.collector.ssi_backfill import assert_bronze_unchanged
from undercurrent.common.clock import HCM, session_date_of


def _write_ssi(bronze: Path, seq: int = 1) -> Path:
    writer = BronzeWriter(bronze)
    ts = datetime(2026, 11, 17, 10, 0, tzinfo=HCM)
    path = writer.write(
        BronzeFrameRecord(
            provider="SSI",
            topic="ssi_daily",
            recv_ts=ts,
            session_date=session_date_of(ts),
            conn_id="c1",
            seq=seq,
            encoding="json",
            payload_json={"data": [{"symbol": "AAA"}]},
            request={
                "call": "get_securities_summary_historical",
                "symbol": "AAA",
                "from": "2026-01-01",
                "to": "2026-01-02",
            },
            v=1,
            key="AAA",
        )
    )
    writer.flush()
    writer.close()
    return path


def test_snapshot_ssi_only_ignores_neo(tmp_path: Path) -> None:
    bronze = tmp_path / "bronze"
    neo_dir = bronze / "2026-11-17" / "NEO"
    neo_dir.mkdir(parents=True)
    (neo_dir / "trade-00.jsonl.zst").write_bytes(b"neo-bytes")
    _write_ssi(bronze)
    snap = backfill._snapshot_ssi_bronze(bronze)
    assert snap
    assert all("/SSI/" in str(p).replace("\\", "/") for p in snap)
    assert not any("/NEO/" in str(p).replace("\\", "/") for p in snap)


def test_prefix_hash_stable_after_append(tmp_path: Path) -> None:
    bronze = tmp_path / "bronze"
    path = _write_ssi(bronze, seq=1)
    before = backfill._snapshot_ssi_bronze(bronze)
    # Append more bytes without rewriting prefix (simulate writer append).
    with path.open("ab") as fh:
        fh.write(b"\x00extra")
    assert_bronze_unchanged(before, bronze)


def test_detects_rewrite(tmp_path: Path) -> None:
    bronze = tmp_path / "bronze"
    path = _write_ssi(bronze, seq=1)
    before = backfill._snapshot_ssi_bronze(bronze)
    path.write_bytes(b"rewritten-content-not-prefix")
    with pytest.raises(AssertionError, match="rewritten|truncated"):
        assert_bronze_unchanged(before, bronze)
