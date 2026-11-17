"""FORMULAS §S1 — CONT fills, lunch pause, virtual deplete."""

from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from undercurrent.execution.simulator import (
    IntervalContext,
    SimOrderState,
    advance_order_on_interval,
    snap_from_levels,
)

HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def _ts(h: int, m: int, s: int = 0) -> datetime:
    return datetime(2026, 11, 16, h, m, s, tzinfo=HCM)


def test_cont_fill_and_lunch_zero() -> None:
    snap0 = snap_from_levels(bid=[(100.0, 1000)], ask=[(101.0, 500), (102.0, 500)])
    snap1 = snap_from_levels(bid=[(100.0, 1000)], ask=[(101.0, 400), (102.0, 500)])
    order = SimOrderState(
        order_id=1,
        symbol="VIC",
        side="BUY",
        qty=300,
        limit_px=None,
        rho=1.0,
        arrival_ts=_ts(10, 0),
        status="WORKING",
        research_mode=True,
        ceil_px=Decimal("110"),
        floor_px=Decimal("90"),
    )
    ctx_cont = IntervalContext(
        t0=_ts(10, 0),
        t1=_ts(10, 0, 1),
        delta_v=1000,
        phase="CONT_AM",
        snap0=snap0,
        snap1=snap1,
        exec_at_price={Decimal("101"): 100},
    )
    fill = advance_order_on_interval(order, ctx_cont, fee_rate=0.0015)
    assert fill is not None
    assert fill.qty > 0
    filled = order.filled_qty

    ctx_lunch = IntervalContext(
        t0=_ts(11, 30),
        t1=_ts(11, 31),
        delta_v=5000,
        phase="BREAK",
        snap0=snap1,
        snap1=snap1,
    )
    assert advance_order_on_interval(order, ctx_lunch, fee_rate=0.0015) is None
    assert order.filled_qty == filled
