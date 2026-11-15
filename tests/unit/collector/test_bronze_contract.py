from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import jsonschema

from undercurrent.collector.bronze_models import BronzeFrameRecord
from undercurrent.common.clock import HCM, session_date_of

SCHEMA = Path("specs/001-neo-collector/contracts/bronze-record.schema.json")


def test_bronze_record_matches_schema() -> None:
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    ts = datetime(2026, 11, 17, 10, 0, tzinfo=HCM)
    rec = BronzeFrameRecord(
        provider="NEO",
        topic="stockInfo",
        recv_ts=ts,
        session_date=session_date_of(ts),
        conn_id="abc",
        seq=0,
        encoding="b64",
        payload_b64="YQ==",
        type_id=1,
        key="HPG",
    )
    jsonschema.validate(rec.to_dict(), schema)
