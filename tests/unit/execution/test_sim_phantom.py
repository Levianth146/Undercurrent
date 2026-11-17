"""FORMULAS §S1 / §B6 / §B8 — phantom only for absent-inside-window."""

from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from undercurrent.execution.simulator import (
    IntervalContext,
    SimOrderState,
    advance_order_on_interval,
    fillable_at_level,
    snap_from_levels,
)

HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def test_absent_inside_window_is_phantom() -> None:
    # amax_t1 = 104 ≥ 103 → 103 absent inside window → phantom
    snap0 = snap_from_levels(
        bid=[(100.0, 100)],
        ask=[(101.0, 200), (102.0, 200), (103.0, 6900)],
    )
    snap1 = snap_from_levels(
        bid=[(100.0, 100)],
        ask=[(101.0, 200), (102.0, 200), (104.0, 50)],
    )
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
        exec_at_price={},
    )
    advance_order_on_interval(order, ctx, fee_rate=0.0015)
    assert order.phantom_refused_qty >= 6900
    assert order.filled_qty <= 400


def test_absent_outside_window_not_phantom() -> None:
    # amax_t1 = 102 < 103 → level left visible window → NOT phantom (§B6)
    snap0 = snap_from_levels(
        bid=[(100.0, 100)],
        ask=[(101.0, 200), (102.0, 200), (103.0, 6900)],
    )
    snap1 = snap_from_levels(bid=[(100.0, 100)], ask=[(101.0, 200), (102.0, 200)])
    order = SimOrderState(
        order_id=2,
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
        exec_at_price={},
    )
    advance_order_on_interval(order, ctx, fee_rate=0.0015)
    assert order.phantom_refused_qty == 0
    assert order.filled_qty <= 400


def test_phantom_counted_min_refused_and_remaining_need() -> None:
    # After filling 100 at L1, rem=50 at vanished L3 (6900) → count 50 not 6900
    fillable, refused = fillable_at_level(
        qty0=6900, qty1=0, exec_sum=0, outside_window=False
    )
    assert refused == 6900
    assert fillable == 0
    snap0 = snap_from_levels(
        bid=[(100.0, 100)],
        ask=[(101.0, 100), (103.0, 6900), (104.0, 10)],
    )
    snap1 = snap_from_levels(
        bid=[(100.0, 100)],
        ask=[(101.0, 100), (104.0, 10)],
    )
    order = SimOrderState(
        order_id=3,
        symbol="VIC",
        side="BUY",
        qty=200,  # lot-rounded want=200; fill 100 at L1 → rem=100 at phantom L3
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
        exec_at_price={},
    )
    advance_order_on_interval(order, ctx, fee_rate=0.0015)
    assert order.filled_qty == 100
    assert order.phantom_refused_qty == 100  # min(6900, rem=100)




def test_outside_window_fillable_only_via_exec() -> None:
    fillable, refused = fillable_at_level(
        qty0=1000, qty1=None, exec_sum=300, outside_window=True
    )
    assert refused == 0
    assert fillable == 300
