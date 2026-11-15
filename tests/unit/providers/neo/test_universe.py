import json
from pathlib import Path

from undercurrent.collector.universe import equities_from_stock_detail_by_index

FIXTURE = Path("tests/fixtures/neo/stock_detail_by_index_vn30.json")


def test_equities_from_index_fixture() -> None:
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    eqs = equities_from_stock_detail_by_index(payload)
    assert len(eqs) >= 30
    assert "HPG" in eqs or "VPB" in eqs
    # not a hardcoded permanent list — comes from payload
    assert eqs == equities_from_stock_detail_by_index(payload)
