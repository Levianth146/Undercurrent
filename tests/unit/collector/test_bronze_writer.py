from __future__ import annotations

import base64
from datetime import datetime
from pathlib import Path

import pytest

from undercurrent.collector.bronze_models import BronzeFrameRecord
from undercurrent.collector.bronze_writer import BronzeWriter, read_bronze_file
from undercurrent.common.clock import HCM, session_date_of
from undercurrent.providers.neo.peek import STOCK_INFO, encode_test_frame


def test_bronze_round_trip(tmp_path: Path) -> None:
    writer = BronzeWriter(tmp_path)
    raw = encode_test_frame(STOCK_INFO, "VPB")
    ts = datetime(2026, 11, 17, 10, 0, tzinfo=HCM)
    conn = "c1"
    rec = BronzeFrameRecord(
        provider="NEO",
        topic="stockInfo",
        recv_ts=ts,
        session_date=session_date_of(ts),
        conn_id=conn,
        seq=writer.next_seq(conn),
        encoding="b64",
        payload_b64=base64.b64encode(raw).decode(),
        type_id=STOCK_INFO,
        key="VPB",
    )
    path = writer.write(rec)
    writer.close()
    assert "2026-11-17" in str(path)
    assert path.name.startswith("stockInfo-")
    rows = read_bronze_file(path)
    assert len(rows) == 1
    assert base64.b64decode(rows[0]["payload_b64"]) == raw
    assert rows[0]["key"] == "VPB"


def test_rejects_secret_fields() -> None:
    ts = datetime(2026, 11, 17, 10, 0, tzinfo=HCM)
    with pytest.raises(ValueError, match="forbidden"):
        BronzeFrameRecord(
            provider="NEO",
            topic="rest_snapshot",
            recv_ts=ts,
            session_date=session_date_of(ts),
            conn_id="c",
            seq=0,
            encoding="json",
            payload_json={"access_token": "secret"},
        )
