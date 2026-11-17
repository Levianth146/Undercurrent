"""FORMULAS §S1 — accumulated ρ·ΔV credit; lot fills without starvation."""

from __future__ import annotations

from datetime import datetime, timedelta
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


def _snap(ask_qty: int = 500) -> object:
    return snap_from_levels(
        bid=[(248000.0, 1000)],
        ask=[(248100.0, ask_qty), (248200.0, 400)],
    )


def test_small_delta_v_accumulates_to_lot_fill() -> None:
    """ρ·ΔV < 100 each interval must accumulate; 200-share order fills in few seconds."""
    t0 = datetime(2026, 11, 16, 13, 4, 3, tzinfo=HCM)
    order = SimOrderState(
        order_id=1,
        symbol="VIC",
        side="BUY",
        qty=200,
        limit_px=None,
        rho=0.10,
        arrival_ts=t0,
        status="WORKING",
        research_mode=True,
        ceil_px=Decimal("300000"),
    )
    snap = _snap(800)
    # Normal VIC-ish prints: ~200 shares / 0.5s → ρ·ΔV = 20/interval
    elapsed = timedelta(0)
    for _ in range(40):
        if order.status != "WORKING":
            break
        t1 = t0 + elapsed + timedelta(milliseconds=500)
        ctx = IntervalContext(
            t0=t0 + elapsed,
            t1=t1,
            delta_v=200,
            phase="CONT_PM",
            snap0=snap,
            snap1=snap,
            exec_at_price={Decimal("248100"): 50},
        )
        advance_order_on_interval(order, ctx, fee_rate=0.0015)
        # refresh book depth for next walk
        order.book = None
        elapsed += timedelta(milliseconds=500)
    assert order.filled_qty == 200
    assert order.status == "FILLED"
    assert elapsed <= timedelta(seconds=15)


def test_credit_never_exceeds_tape_allowance() -> None:
    t0 = datetime(2026, 11, 16, 13, 4, 0, tzinfo=HCM)
    rho = 0.10
    order = SimOrderState(
        order_id=2,
        symbol="VIC",
        side="BUY",
        qty=500,
        limit_px=None,
        rho=rho,
        arrival_ts=t0,
        status="WORKING",
        research_mode=True,
        ceil_px=Decimal("300000"),
    )
    snap = _snap(2000)
    sum_rho_dv = 0.0
    for i in range(30):
        dv = 30 + (i % 7)  # often < 100 after ρ
        sum_rho_dv += rho * dv
        ctx = IntervalContext(
            t0=t0 + timedelta(seconds=i),
            t1=t0 + timedelta(seconds=i + 1),
            delta_v=dv,
            phase="CONT_PM",
            snap0=snap,
            snap1=snap,
            exec_at_price={},
        )
        advance_order_on_interval(order, ctx, fee_rate=0.0015)
        order.book = None
        # credit + filled ≤ Σ ρ·ΔV (+ float crumb)
        assert order.part_credit + order.filled_qty <= sum_rho_dv + 1e-6
        assert order.part_credit >= -1e-9


def test_shared_rho_portfolio_credit_accumulates() -> None:
    t0 = datetime(2026, 11, 16, 13, 5, 0, tzinfo=HCM)
    orders = [
        SimOrderState(
            order_id=10 + i,
            symbol="VIC",
            side="BUY",
            qty=100,
            limit_px=None,
            rho=0.10,
            arrival_ts=t0,
            status="WORKING",
            research_mode=False,
            ceil_px=Decimal("300000"),
        )
        for i in range(2)
    ]
    snap = _snap(500)
    port_credit = 0.0
    for i in range(25):
        ctx = IntervalContext(
            t0=t0 + timedelta(seconds=i),
            t1=t0 + timedelta(seconds=i + 1),
            delta_v=80,  # ρ_p·ΔV = 8 per interval — must accumulate
            phase="CONT_PM",
            snap0=snap,
            snap1=snap,
            exec_at_price={Decimal("248100"): 20},
        )
        _, port_credit = allocate_user_orders(
            orders,
            ctx,
            rho_portfolio=0.10,
            fee_rate=0.0015,
            portfolio_credit=port_credit,
        )
        for o in orders:
            o.book = None
    filled = sum(o.filled_qty for o in orders)
    assert filled >= 100  # at least one lot across the two orders
