"""FORMULAS §S1 — PHANTOM_REFUSED split into refused_at_pull vs refused_cancel."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from undercurrent.execution.simulator import (
    IntervalContext,
    PullWindow,
    SimOrderState,
    advance_order_on_interval,
    finalize_phantom_split,
    snap_from_levels,
)
from undercurrent.execution.tca import build_tca, tca_to_dict

HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def test_vic_wall_refused_at_pull_when_matched() -> None:
    """248300 wall vanish matches §B8 pull window → refused_at_pull."""
    t0 = datetime(2026, 11, 16, 13, 4, 3, 386000, tzinfo=HCM)
    t1 = datetime(2026, 11, 16, 13, 4, 37, 900000, tzinfo=HCM)
    snap0 = snap_from_levels(
        bid=[(248000.0, 1000)],
        ask=[(248100.0, 200), (248200.0, 400), (248300.0, 6900)],
    )
    snap1 = snap_from_levels(
        bid=[(248000.0, 1000)],
        ask=[(248100.0, 200), (248200.0, 400), (248400.0, 50)],
    )
    order = SimOrderState(
        order_id=1,
        symbol="VIC",
        side="BUY",
        qty=40000,
        limit_px=None,
        rho=1.0,
        arrival_ts=t0,
        status="WORKING",
        research_mode=True,
        ceil_px=Decimal("300000"),
    )
    ctx = IntervalContext(
        t0=t0,
        t1=t1,
        delta_v=100000,
        phase="CONT_PM",
        snap0=snap0,
        snap1=snap1,
        exec_at_price={},
    )
    advance_order_on_interval(order, ctx, fee_rate=0.0015)
    assert order.phantom_refused_qty >= 6900
    pulls = [
        PullWindow(
            symbol="VIC",
            side="ASK",
            price=Decimal("248300"),
            t0=t0,
            t1=t1,
        )
    ]
    finalize_phantom_split(order, pulls)
    assert order.refused_at_pull_qty >= 6900
    assert order.refused_at_pull_vnd >= Decimal(6900) * Decimal("248300")
    assert (
        order.refused_at_pull_qty + order.refused_cancel_qty
        == order.phantom_refused_qty
    )
    tca = build_tca(
        side="BUY",
        qty=order.qty,
        fills=order.fills,
        p_dec=Decimal("248050"),
        p_arr=Decimal("248050"),
        p_end=Decimal("248050"),
        status="PARTIAL_EOD",
        phantom_refused_qty=order.phantom_refused_qty,
        phantom_refused_vnd=order.phantom_refused_vnd,
        refused_at_pull_qty=order.refused_at_pull_qty,
        refused_at_pull_vnd=order.refused_at_pull_vnd,
        refused_cancel_qty=order.refused_cancel_qty,
        refused_cancel_vnd=order.refused_cancel_vnd,
        forecast_impact_bps=(16.0, 30.0),
    )
    d = tca_to_dict(tca)
    assert d["refused_at_pull_qty"] == order.refused_at_pull_qty
    assert d["phantom_refused_qty"] == order.phantom_refused_qty


def test_vanished_without_pull_is_refused_cancel() -> None:
    t0 = datetime(2026, 11, 16, 10, 0, 0, tzinfo=HCM)
    t1 = datetime(2026, 11, 16, 10, 0, 1, tzinfo=HCM)
    snap0 = snap_from_levels(
        bid=[(100.0, 100)],
        ask=[(101.0, 200), (102.0, 200), (103.0, 500)],
    )
    snap1 = snap_from_levels(
        bid=[(100.0, 100)],
        ask=[(101.0, 200), (102.0, 200), (104.0, 50)],
    )
    order = SimOrderState(
        order_id=2,
        symbol="VIC",
        side="BUY",
        qty=1000,
        limit_px=None,
        rho=1.0,
        arrival_ts=t0,
        status="WORKING",
        research_mode=True,
        ceil_px=Decimal("200"),
    )
    ctx = IntervalContext(
        t0=t0,
        t1=t1,
        delta_v=50000,
        phase="CONT_AM",
        snap0=snap0,
        snap1=snap1,
        exec_at_price={},
    )
    advance_order_on_interval(order, ctx, fee_rate=0.0015)
    assert order.phantom_refused_qty > 0
    finalize_phantom_split(order, pulls=[])  # no matching pull
    assert order.refused_at_pull_qty == 0
    assert order.refused_cancel_qty == order.phantom_refused_qty
