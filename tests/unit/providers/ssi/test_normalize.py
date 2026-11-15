from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from undercurrent.providers.ssi.normalize import normalize_market_payload, to_plain
from undercurrent.providers.ssi.schemas import DailyBarRow


class _Side(Enum):
    BUY = "BUY"


@dataclass
class _Row:
    symbol: str
    close_price: float
    side: _Side


def test_normalize_list_of_dataclasses() -> None:
    raw = [_Row(symbol="AAA", close_price=100.0, side=_Side.BUY)]
    out = normalize_market_payload(raw)
    assert out == {
        "data": [{"symbol": "AAA", "close_price": 100.0, "side": "BUY"}]
    }


def test_daily_bar_row_snake_case() -> None:
    row = DailyBarRow.model_validate(
        {
            "symbol": "AAA",
            "trading_date": "2026/01/02",
            "open_price": 100,
            "high_price": 101,
            "low_price": 99,
            "close_price": 100.5,
            "total_match": 1000,
            "ceiling": None,
            "floor": None,
            "ref_price": None,
        }
    )
    assert row.symbol == "AAA"
    assert row.total_match == 1000
    assert row.ceiling is None


def test_to_plain_dict_passthrough() -> None:
    assert to_plain({"a": 1}) == {"a": 1}
