"""FORMULAS §B8 / §S1 — NetCancel qty is PHANTOM_REFUSED, never filled."""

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


def test_net_cancel_becomes_phantom_refused() -> None:
    # Level 103 has 6900 at t0, vanishes at t1 with no market exec → all phantom
    snap0 = snap_from_levels(
        bid=[(100.0, 100)],
        ask=[(101.0, 200), (102.0, 200), (103.0, 6900)],
    )
    snap1 = snap_from_levels(bid=[(100.0, 100)], ask=[(101.0, 200), (102.0, 200)])
    order = SimOrderState(
        order_id=1,
        symbol="VIC",
        side="BUY",
        qty=10000,
        limit_px=None,
        rho=1.0,
        arrival_ts=datetime(2026, 11, 16, 13, 4, 3, tzinfo=HCM),
        status="WORKING",
        research_mode=True,
        ceil_px=Decimal("200"),
    )
    ctx = IntervalContext(
        t0=datetime(2026, 11, 16, 13, 4, 3, tzinfo=HCM),
        t1=datetime(2026, 11, 16, 13, 4, 38, tzinfo=HCM),
        delta_v=100000,
        phase="CONT_PM",
        snap0=snap0,
        snap1=snap1,
        exec_at_price={},  # no prints at 103
    )
    advance_order_on_interval(order, ctx, fee_rate=0.0015)
    assert order.phantom_refused_qty >= 6900
    # Must not have filled the vanished 6900 wall
    assert order.filled_qty <= 400
