"""Unit helpers for market-strip front-month / basis mapping."""

from __future__ import annotations

from datetime import date
from unittest.mock import MagicMock

from undercurrent.api.routers.market import _front_month_symbol, _fut_px, _parse_ltd


def test_parse_ltd_formats() -> None:
    assert _parse_ltd("19/11/2026") == date(2026, 11, 19)
    assert _parse_ltd("2026-12-17") == date(2026, 12, 17)
    assert _parse_ltd(None) is None


def test_fut_px_prefers_last_then_mid() -> None:
    assert _fut_px({"last_px": 1787.9}) == 1787.9
    assert _fut_px({"bid_px_1": 10, "ask_px_1": 12}) == 11.0
    assert _fut_px({}) is None


def test_front_month_uses_meta_ltd() -> None:
    conn = MagicMock()
    conn.execute.return_value.mappings.return_value.all.return_value = [
        {"symbol": "41I1GC000", "meta": {"lastTradingDate": "17/12/2026"}},
        {"symbol": "41I1GB000", "meta": {"lastTradingDate": "19/11/2026"}},
    ]
    assert _front_month_symbol(conn, session_date=date(2026, 11, 19)) == "41I1GB000"
    assert _front_month_symbol(conn, session_date=date(2026, 11, 20)) == "41I1GC000"
