from __future__ import annotations

from datetime import datetime
from pathlib import Path

from undercurrent.collector.bronze_models import BronzeFrameRecord
from undercurrent.collector.bronze_writer import BronzeWriter
from undercurrent.collector.ssi_universe import resolve_pull_universe
from undercurrent.common.clock import HCM, session_date_of


def test_fallback_when_neo_list_missing(tmp_path: Path) -> None:
    cfg = tmp_path / "universe.yaml"
    cfg.write_text("indices: [VNINDEX, VN30]\nextra_equities: [XYZ]\n", encoding="utf-8")
    bronze = tmp_path / "bronze"
    bronze.mkdir()
    pu = resolve_pull_universe(
        bronze_dir=bronze,
        universe_config=cfg,
        ssi_constituents={"data": [{"Symbol": "AAA"}, {"Symbol": "BBB"}]},
    )
    assert pu.neo_source == "unavailable"
    assert pu.neo_unavailable_message == "NEO universe list unavailable in bronze"
    assert "AAA" in pu.equities and "XYZ" in pu.equities
    assert "CONFIG" in pu.origins["XYZ"]
    assert "SSI" in pu.origins["AAA"]


def test_union_with_neo_universe_event(tmp_path: Path) -> None:
    cfg = tmp_path / "universe.yaml"
    cfg.write_text("indices: [VNINDEX, VN30]\nextra_equities: []\n", encoding="utf-8")
    bronze = tmp_path / "bronze"
    writer = BronzeWriter(bronze)
    ts = datetime(2026, 11, 17, 9, 0, tzinfo=HCM)
    writer.write(
        BronzeFrameRecord(
            provider="NEO",
            topic="_conn",
            recv_ts=ts,
            session_date=session_date_of(ts),
            conn_id="c1",
            seq=0,
            encoding="json",
            payload_json={
                "event": "universe",
                "detail": {"equities": ["NEO1", "SHARED"]},
            },
        )
    )
    pu = resolve_pull_universe(
        bronze_dir=bronze,
        universe_config=cfg,
        ssi_constituents={"data": [{"Symbol": "SHARED"}, {"Symbol": "SSI1"}]},
    )
    assert pu.neo_source == "bronze_universe"
    assert set(pu.equities) == {"NEO1", "SHARED", "SSI1"}
    assert "NEO" in pu.origins["NEO1"]
    assert "SSI" in pu.origins["SSI1"]
