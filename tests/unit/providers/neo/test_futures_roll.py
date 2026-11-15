import json
from datetime import date
from pathlib import Path

from undercurrent.collector.universe import pick_front_next_futures

FIXTURE = Path("tests/fixtures/neo/fu_stock_detail.json")


def test_pick_front_next_by_last_trading_date() -> None:
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    # Fixture lastTradingDate for 41I1GB000 = 19/11/2026, 41I1GC000 = 17/12/2026
    picked = pick_front_next_futures(payload, today=date(2026, 11, 15))
    assert len(picked) == 2
    assert picked[0].code == "41I1GB000"
    assert picked[1].code == "41I1GC000"
    assert picked[0].last_trading_date < picked[1].last_trading_date


def test_never_parses_month_from_code() -> None:
    payload = {
        "data": {
            "content": [
                {
                    "symbol": "41I1H3000",
                    "lastTradingDate": "18/03/2027",
                },
                {
                    "symbol": "41I1GB000",
                    "lastTradingDate": "19/11/2026",
                },
            ]
        }
    }
    picked = pick_front_next_futures(payload, today=date(2026, 11, 15))
    assert [p.code for p in picked] == ["41I1GB000", "41I1H3000"]
