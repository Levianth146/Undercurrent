from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import jsonschema

from undercurrent.collector.bronze_models import BronzeFrameRecord
from undercurrent.common.clock import HCM, session_date_of


def test_ssi_bronze_matches_schema() -> None:
    schema_path = Path("specs/013-ssi-history-backfill/contracts/bronze-ssi-record.schema.json")
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    ts = datetime(2026, 11, 17, 10, 0, tzinfo=HCM)
    rec = BronzeFrameRecord(
        provider="SSI",
        topic="ssi_daily",
        recv_ts=ts,
        session_date=session_date_of(ts),
        conn_id="abc",
        seq=1,
        encoding="json",
        payload_json={"data": []},
        request={
            "call": "get_securities_summary_historical",
            "symbol": "AAA",
            "from": "2026-01-01",
            "to": "2026-01-30",
        },
        v=1,
        key="AAA",
    )
    jsonschema.validate(rec.to_dict(), schema)
