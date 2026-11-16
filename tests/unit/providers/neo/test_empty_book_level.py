"""Review fix #3: empty string bid/ask → NULL, no flag, no issue."""

from __future__ import annotations

from datetime import UTC, datetime

from undercurrent.providers.neo.mapper import map_stock_info_quote, parse_book_price


def test_empty_string_book_level_is_null_no_flag() -> None:
    px, flags, code = parse_book_price(
        "", exchange="HOSE", phase="CONT_AM", field="bidPrice1"
    )
    assert px is None
    assert flags == []
    assert code is None

    q, events = map_stock_info_quote(
        {
            "symbol": "FPT",
            "bidPrice1": "",
            "askPrice1": "",
            "bidVol1": None,
            "askVol1": None,
        },
        recv_ts=datetime(2026, 11, 16, 2, 30, tzinfo=UTC),
        raw=b"x",
        bronze_ref="t:1",
        phase="CONT_AM",
    )
    assert q.bid_px_1 is None
    assert q.ask_px_1 is None
    assert q.quality_flags == []
    assert events == []
