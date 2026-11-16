from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pytest

from undercurrent.collector.bronze_models import BronzeFrameRecord
from undercurrent.collector.bronze_writer import BronzeWriter, read_bronze_file
from undercurrent.collector.main import _conn_record
from undercurrent.common.clock import HCM, session_date_of


def test_conn_record_writes_dict_payload(tmp_path: Path) -> None:
    writer = BronzeWriter(tmp_path)
    _conn_record(
        writer,
        conn_id="abc",
        event="universe_refresh",
        detail={"equities_removed": ["HPG"]},
    )
    writer.flush()
    writer.close()
    rows = read_bronze_file(next(tmp_path.rglob("_conn-*.jsonl.zst")))
    assert isinstance(rows[0]["payload_json"], dict)
    assert rows[0]["payload_json"]["event"] == "universe_refresh"
    assert rows[0]["payload_json"]["detail"]["equities_removed"] == ["HPG"]


def test_payload_json_rejects_str_repr() -> None:
    ts = datetime(2026, 11, 16, 9, 0, tzinfo=HCM)
    with pytest.raises(ValueError, match="dict"):
        BronzeFrameRecord(
            provider="NEO",
            topic="_conn",
            recv_ts=ts,
            session_date=session_date_of(ts),
            conn_id="c",
            seq=0,
            encoding="json",
            payload_json="{'event': 'token_refresh'}",  # type: ignore[arg-type]
        )
