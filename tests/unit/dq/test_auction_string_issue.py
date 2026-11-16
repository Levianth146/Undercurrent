"""Review fix #4: auction_string_issue wired; flags name the field, never 'price'."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from undercurrent.dq.checks.core import auction_string_issue, update_market_session
from undercurrent.dq.state import IngestState
from undercurrent.providers.neo.mapper import map_stock_info_quote


def test_auction_string_grace_then_malformed_field_name() -> None:
    state = IngestState()
    t0 = datetime(2026, 11, 16, 2, 30, tzinfo=UTC)
    update_market_session(market="HOSE", status="ATO", ts=t0, state=state)
    leave = t0 + timedelta(seconds=1)
    update_market_session(market="HOSE", status="LO", ts=leave, state=state)

    within = leave + timedelta(seconds=5)
    iss = auction_string_issue(
        field="bidPrice1",
        phase="CONT_AM",
        ts=within,
        market="HOSE",
        state=state,
        symbol="FPT",
        session_date=within.date(),
    )
    assert iss is not None
    assert iss.issue_type == "AUCTION_CARRYOVER"
    assert iss.details["field"] == "bidPrice1"

    late = leave + timedelta(seconds=11)
    iss2 = auction_string_issue(
        field="askPrice1",
        phase="CONT_AM",
        ts=late,
        market="HOSE",
        state=state,
        symbol="FPT",
        session_date=late.date(),
    )
    assert iss2 is not None
    assert iss2.issue_type == "MALFORMED_FIELD"
    assert iss2.details["field"] == "askPrice1"

    q, events = map_stock_info_quote(
        {"symbol": "FPT", "bidPrice1": "ATO", "askPrice1": "100.0"},
        recv_ts=late,
        raw=b"y",
        bronze_ref="t:2",
        phase="CONT_AM",
    )
    assert events == [("bidPrice1", "AUCTION_OR_MALFORMED")]
    assert "MALFORMED_FIELD:bidPrice1" in q.quality_flags
    assert "MALFORMED_FIELD:price" not in q.quality_flags
