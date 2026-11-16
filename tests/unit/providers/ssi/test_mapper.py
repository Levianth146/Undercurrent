from __future__ import annotations

from decimal import Decimal

from undercurrent.providers.ssi.mapper import map_equity_daily, map_index_daily


def test_equity_net_is_buy_minus_sell() -> None:
    bar = map_equity_daily(
        {
            "symbol": "FPT",
            "trading_date": "2026/11/14",
            "open_price": 100000,
            "highest_price": 101000,
            "lowest_price": 99000,
            "close_price": 100500,
            "total_match": 1000,
            "total_match_value": 100500000,
            "total_foreign_buy": 5000,
            "total_foreign_sell": 2000,
        }
    )
    assert bar.foreign_net_val == Decimal("3000")
    assert bar.foreign_buy_val == Decimal("5000")


def test_index_buy_sell_null_never_zero() -> None:
    bar = map_index_daily(
        {
            "symbol": "VN30",
            "trading_date": "2026/11/14",
            "index_value": 1200.5,
            "total_foreign_buy": 0,
            "total_foreign_sell": 0,
            "net_purchases_foreign_value": 12345,
            "total_prop_trading_buy": 1,
        }
    )
    assert bar.foreign_buy_val is None
    assert bar.foreign_sell_val is None
    assert bar.foreign_net_val == Decimal("12345")
    assert bar.open_px is None
    assert bar.meta and bar.meta.get("total_prop_trading_buy") == 1
