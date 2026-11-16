from __future__ import annotations

from decimal import Decimal

from undercurrent.providers.ssi.mapper import map_equity_daily, map_index_daily


def test_equity_val_from_value_fields_not_shares() -> None:
    """total_foreign_buy/_sell are shares; *_value are VND."""
    bar = map_equity_daily(
        {
            "symbol": "FPT",
            "trading_date": "2026/10/21",
            "open_price": 100000,
            "highest_price": 101000,
            "lowest_price": 99000,
            "close_price": 100500,
            "total_match": 1000,
            "total_match_value": 100500000,
            "total_foreign_buy": 5000,  # shares — must NOT land in *_val
            "total_foreign_sell": 2000,
            "total_foreign_buy_value": 78_901_443_900,
            "total_foreign_sell_value": 10_000_000_000,
        }
    )
    assert bar.foreign_buy_val == Decimal("78901443900")
    assert bar.foreign_sell_val == Decimal("10000000000")
    assert bar.foreign_net_val == Decimal("68901443900")
    assert bar.meta is not None
    assert bar.meta["foreign_buy_vol"] == 5000
    assert bar.meta["foreign_sell_vol"] == 2000


def test_equity_value_only_when_shares_present() -> None:
    bar = map_equity_daily(
        {
            "symbol": "FPT",
            "trading_date": "2026/11/14",
            "open_price": 1,
            "highest_price": 1,
            "lowest_price": 1,
            "close_price": 1,
            "total_match": 1,
            "total_match_value": 1,
            "total_foreign_buy": 5000,
            "total_foreign_sell": 2000,
            # no *_value → val fields None
        }
    )
    assert bar.foreign_buy_val is None
    assert bar.foreign_sell_val is None
    assert bar.foreign_net_val is None
    assert bar.meta and bar.meta["foreign_buy_vol"] == 5000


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
