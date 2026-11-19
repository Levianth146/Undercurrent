"""Review fix #1: unwrap rest_snapshot kind/body/data/content → OI per symbol."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import zstandard as zstd

from undercurrent.dq.state import IngestState
from undercurrent.providers.neo.mapper import apply_rest_snapshot_oi, iter_fu_stock_detail_rows
from undercurrent.store.bronze_reader import iter_bronze_merged
from undercurrent.store.ingest import run_ingest

HCM = ZoneInfo("Asia/Ho_Chi_Minh")
SLICE = Path("tests/fixtures/neo/bronze_slice_2026-11-16")


def test_unwrap_rest_snapshot_content_rows() -> None:
    path = SLICE / "NEO" / "rest_snapshot-09.jsonl.zst"
    raw = zstd.ZstdDecompressor().decompress(path.read_bytes())
    obj = json.loads(raw.splitlines()[0])
    payload = obj["payload_json"]
    rows = iter_fu_stock_detail_rows(payload)
    assert any(r.get("symbol") == "41I1GB000" and int(r["openInterest"]) == 32845 for r in rows)


def test_oi_attached_to_stream_rows_after_0920() -> None:
    code, state, _issues, _t = run_ingest(
        session_date="2026-11-16", bronze_root=SLICE, dry_run=True
    )
    assert code == 0
    # rest_snapshot lands at 09:20:00.558…; as-of after that attaches OI
    after = datetime(2026, 11, 16, 9, 20, 1, tzinfo=HCM)
    assert state.asof_oi("41I1GB000", after) == 32845
    assert state.oi_non_null > 0
    seen_rest = False
    for rec in iter_bronze_merged(SLICE, "2026-11-16"):
        if rec.topic == "rest_snapshot":
            seen_rest = True
            st = IngestState()
            assert apply_rest_snapshot_oi(rec.payload, recv_ts=rec.recv_ts, state=st) >= 1
            assert st.asof_oi("41I1GB000", rec.recv_ts) == 32845
            break
    assert seen_rest
