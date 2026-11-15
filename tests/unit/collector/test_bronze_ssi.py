from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pytest

from undercurrent.collector.bronze_models import BronzeFrameRecord
from undercurrent.collector.bronze_writer import BronzeWriter, read_bronze_file
from undercurrent.common.clock import HCM, session_date_of


def test_ssi_bronze_path_and_request(tmp_path: Path) -> None:
    writer = BronzeWriter(tmp_path)
    ts = datetime(2026, 11, 17, 10, 0, tzinfo=HCM)
    rec = BronzeFrameRecord(
        provider="SSI",
        topic="ssi_daily",
        recv_ts=ts,
        session_date=session_date_of(ts),
        conn_id="c1",
        seq=writer.next_seq("c1"),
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
    path = writer.write(rec)
    assert "/SSI/" in str(path).replace("\\", "/")
    assert path.name.startswith("ssi_daily-")
    rows = read_bronze_file(path)
    assert rows[0]["provider"] == "SSI"
    assert rows[0]["request"]["symbol"] == "AAA"


def test_ssi_rejects_secrets() -> None:
    ts = datetime(2026, 11, 17, 10, 0, tzinfo=HCM)
    with pytest.raises(ValueError, match="forbidden"):
        BronzeFrameRecord(
            provider="SSI",
            topic="ssi_daily",
            recv_ts=ts,
            session_date=session_date_of(ts),
            conn_id="c",
            seq=0,
            encoding="json",
            payload_json={"api_secret": "x"},
            request={
                "call": "x",
                "symbol": "A",
                "from": "2026-01-01",
                "to": "2026-01-02",
            },
        )
