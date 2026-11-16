"""Review fix #7: float32-derived decimals rounded to 2 dp."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from undercurrent.providers.neo.mapper import map_market_info, map_stock_info_quote, round_dp


def test_round_float32_index_and_percent() -> None:
    assert round_dp(-0.7799999713897705, 2) == Decimal("-0.78")
    assert round_dp(-0.03999999910593033, 2) == Decimal("-0.04")
    assert round_dp(1.23456, 2) == Decimal("1.23")

    recv = datetime(2026, 11, 16, 2, 14, 50, tzinfo=UTC)
    snap = map_market_info(
        {
            "dateString": "2026-11-16",
            "indexTime": "09:14:50",
            "indexCode": "VN30",
            "indexValue": "1844.13",
            "indexChange": -0.7799999713897705,
            "indexPercentChange": -0.03999999910593033,
        },
        recv_ts=recv,
        raw=b"z",
        bronze_ref="t:1",
    )
    assert snap.change == Decimal("-0.78")
    assert snap.change_pct == Decimal("-0.04")

    q, _ = map_stock_info_quote(
        {
            "symbol": "FPT",
            "percentPriceChange": 0.10000000149011612,
            "bidPrice1": None,
            "askPrice1": None,
        },
        recv_ts=recv,
        raw=b"q",
        bronze_ref="t:2",
        phase="CONT_AM",
    )
    assert q.pct_change == Decimal("0.10")
