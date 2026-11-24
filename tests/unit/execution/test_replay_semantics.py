"""F007 REPLAY semantics: recompute non-research day-D orders from scratch."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from undercurrent.execution.replay_semantics import (
    initial_reserves_from_row,
    order_eligible_for_engine,
    reset_order_state_for_replay,
    sort_orders_for_sim,
)
from undercurrent.execution.simulator import SimOrderState

HCM = ZoneInfo("Asia/Ho_Chi_Minh")
D = date(2026, 11, 16)


def _row(
    *,
    order_id: int = 22,
    status: str = "FILLED",
    research_mode: bool = False,
    decision_ts: datetime | None = None,
    arrival_ts: datetime | None = None,
    side: str = "BUY",
    qty: int = 200,
    reserve_cash_vnd: Decimal | None = Decimal("0"),
    reserve_qty: int | None = 0,
    pretrade: dict | None = None,
) -> dict:
    ts = decision_ts or datetime(2026, 11, 16, 13, 4, 3, 386000, tzinfo=HCM)
    return {
        "order_id": order_id,
        "symbol": "VIC",
        "side": side,
        "qty": qty,
        "limit_px": None,
        "participation": 0.10,
        "decision_ts": ts,
        "arrival_ts": arrival_ts or ts,
        "status": status,
        "research_mode": research_mode,
        "gate_overall": "WARN",
        "reserve_cash_vnd": reserve_cash_vnd,
        "reserve_qty": reserve_qty,
        "pretrade": pretrade
        or {
            "impact_bps": [16.18, 30.34],
            "VWAP_vis": "248100.00",
            "overall": "WARN",
        },
    }


def test_replay_includes_filled_and_partial_on_decision_date() -> None:
    filled = _row(status="FILLED")
    partial = _row(order_id=23, status="PARTIAL_EOD")
    working = _row(order_id=24, status="WORKING", reserve_cash_vnd=Decimal("50000000"))
    assert order_eligible_for_engine(filled, mode="REPLAY", session_date=D)
    assert order_eligible_for_engine(partial, mode="REPLAY", session_date=D)
    assert order_eligible_for_engine(working, mode="REPLAY", session_date=D)


def test_replay_skips_research_and_other_session() -> None:
    research = _row(research_mode=True)
    other_day = _row(
        decision_ts=datetime(2026, 11, 17, 10, 0, tzinfo=HCM),
    )
    rejected = _row(status="REJECTED")
    cancelled = _row(status="CANCELLED")
    assert not order_eligible_for_engine(research, mode="REPLAY", session_date=D)
    assert not order_eligible_for_engine(other_day, mode="REPLAY", session_date=D)
    assert not order_eligible_for_engine(rejected, mode="REPLAY", session_date=D)
    assert not order_eligible_for_engine(cancelled, mode="REPLAY", session_date=D)


def test_live_includes_working_only() -> None:
    working = _row(status="WORKING", reserve_cash_vnd=Decimal("50000000"))
    filled = _row(status="FILLED")
    assert order_eligible_for_engine(working, mode="LIVE", session_date=D)
    assert not order_eligible_for_engine(filled, mode="LIVE", session_date=D)


def test_reset_clears_fills_tca_and_restores_working() -> None:
    row = _row(status="FILLED", reserve_cash_vnd=Decimal("0"))
    state = reset_order_state_for_replay(row, fee_rate=0.0015)
    assert isinstance(state, SimOrderState)
    assert state.order_id == 22
    assert state.status == "WORKING"
    assert state.fills == []
    assert state.filled_qty == 0
    assert state.reserve_initial_cash > 0
    assert state.reserve_cash_vnd == state.reserve_initial_cash


def test_sort_orders_by_arrival_then_id() -> None:
    t0 = datetime(2026, 11, 16, 13, 0, tzinfo=HCM)
    t1 = datetime(2026, 11, 16, 13, 1, tzinfo=HCM)
    a = reset_order_state_for_replay(_row(order_id=30, arrival_ts=t1), fee_rate=0.0015)
    b = reset_order_state_for_replay(_row(order_id=10, arrival_ts=t0), fee_rate=0.0015)
    c = reset_order_state_for_replay(_row(order_id=20, arrival_ts=t0), fee_rate=0.0015)
    ordered = sort_orders_for_sim([a, b, c])
    assert [o.order_id for o in ordered] == [10, 20, 30]


def test_initial_reserves_sell_uses_qty() -> None:
    cash, qty = initial_reserves_from_row(
        _row(side="SELL", qty=500, status="PARTIAL_EOD", reserve_qty=0),
        fee_rate=0.0015,
    )
    assert cash == Decimal(0)
    assert qty == 500
