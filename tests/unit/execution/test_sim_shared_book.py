"""Shared user book + ρ_portfolio vs isolated research copies."""

from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from undercurrent.execution.simulator import (
    IntervalContext,
    SimOrderState,
    advance_order_on_interval,
    allocate_user_orders,
    snap_from_levels,
)

HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def test_user_orders_share_budget_by_arrival() -> None:
    snap0 = snap_from_levels(bid=[(100.0, 1000)], ask=[(101.0, 1000)])
    snap1 = snap_from_levels(bid=[(100.0, 1000)], ask=[(101.0, 0)])
    ctx = IntervalContext(
        t0=datetime(2026, 11, 16, 10, 0, tzinfo=HCM),
        t1=datetime(2026, 11, 16, 10, 0, 1, tzinfo=HCM),
        delta_v=1000,
        phase="CONT_AM",
        snap0=snap0,
        snap1=snap1,
        exec_at_price={Decimal("101"): 1000},
    )
    early = SimOrderState(
        order_id=1,
        symbol="VIC",
        side="BUY",
        qty=1000,
        limit_px=None,
        rho=1.0,
        arrival_ts=datetime(2026, 11, 16, 9, 59, tzinfo=HCM),
        status="WORKING",
        ceil_px=Decimal("200"),
    )
    late = SimOrderState(
        order_id=2,
        symbol="VIC",
        side="BUY",
        qty=1000,
        limit_px=None,
        rho=1.0,
        arrival_ts=datetime(2026, 11, 16, 10, 0, tzinfo=HCM),
        status="WORKING",
        ceil_px=Decimal("200"),
    )
    allocate_user_orders(
        [late, early], ctx, rho_portfolio=0.5, fee_rate=0.0015, portfolio_credit=0.0
    )
    # Shared budget 0.5*1000=500; early arrives first
    assert early.filled_qty + late.filled_qty <= 500
    assert early.filled_qty >= late.filled_qty


def test_research_orders_isolated() -> None:
    snap0 = snap_from_levels(bid=[(100.0, 1000)], ask=[(101.0, 1000)])
    snap1 = snap_from_levels(bid=[(100.0, 1000)], ask=[(101.0, 0)])
    ctx = IntervalContext(
        t0=datetime(2026, 11, 16, 10, 0, tzinfo=HCM),
        t1=datetime(2026, 11, 16, 10, 0, 1, tzinfo=HCM),
        delta_v=1000,
        phase="CONT_AM",
        snap0=snap0,
        snap1=snap1,
        exec_at_price={Decimal("101"): 1000},
    )
    a = SimOrderState(
        order_id=1,
        symbol="VIC",
        side="BUY",
        qty=500,
        limit_px=None,
        rho=1.0,
        arrival_ts=datetime(2026, 11, 16, 10, 0, tzinfo=HCM),
        status="WORKING",
        research_mode=True,
        ceil_px=Decimal("200"),
    )
    b = SimOrderState(
        order_id=2,
        symbol="VIC",
        side="BUY",
        qty=500,
        limit_px=None,
        rho=1.0,
        arrival_ts=datetime(2026, 11, 16, 10, 0, tzinfo=HCM),
        status="WORKING",
        research_mode=True,
        ceil_px=Decimal("200"),
    )
    advance_order_on_interval(a, ctx, fee_rate=0.0015)
    advance_order_on_interval(b, ctx, fee_rate=0.0015)
    assert a.filled_qty == 500
    assert b.filled_qty == 500
