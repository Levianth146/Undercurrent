"""FORMULAS §S3 — P_dec/P_arr are book mid at decision/arrival (VIC 13:04:03.386)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from undercurrent.execution.simulator import (
    IntervalContext,
    SimOrderState,
    advance_order_on_interval,
    mid_from_book,
    snap_from_levels,
)
from undercurrent.execution.tca import build_tca

HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def test_vic_1304_mid_is_248050() -> None:
    """Accepted book at 13:04:03.386: bid1=248000 ask1=248100 → mid=248050."""
    snap = snap_from_levels(
        bid=[(248000.0, 1000)],
        ask=[(248100.0, 200), (248200.0, 400), (248300.0, 6900)],
    )
    assert mid_from_book(snap) == Decimal("248050")


def test_vic_1304_is_bps_uses_mid_not_bid() -> None:
    """Order-12 style: P_exec=248350 on mid 248050 → IS≈12.09 bps (not 14.11 on bid)."""
    decision = datetime(2026, 11, 16, 13, 4, 3, 386000, tzinfo=HCM)
    mid = Decimal("248050")
    # One fill matching engine outcome for order 12
    from undercurrent.execution.simulator import FillSlice

    fills = [
        FillSlice(
            ts=decision,
            px=Decimal("248350"),
            qty=200,
            fee_vnd=Decimal("74505"),
        )
    ]
    tca = build_tca(
        side="BUY",
        qty=200,
        fills=fills,
        p_dec=mid,
        p_arr=mid,
        p_end=mid,
        status="FILLED",
        phantom_refused_qty=0,
        phantom_refused_vnd=Decimal(0),
        forecast_impact_bps=(3.01, 4.01),
    )
    assert tca.IS_bps is not None
    assert abs(float(tca.IS_bps) - 12.094) < 0.01
    # bid1 baseline would be ~14.11 — must not match
    assert abs(float(tca.IS_bps) - 14.1129) > 1.0


def test_engine_style_capture_mid_on_order() -> None:
    """SimOrderState p_dec/p_arr from book mid drive TCA."""
    decision = datetime(2026, 11, 16, 13, 4, 3, 386000, tzinfo=HCM)
    snap0 = snap_from_levels(
        bid=[(248000.0, 1000)],
        ask=[(248100.0, 500), (248200.0, 400)],
    )
    snap1 = snap_from_levels(
        bid=[(248000.0, 1000)],
        ask=[(248100.0, 300), (248200.0, 400)],
    )
    mid = mid_from_book(snap0)
    order = SimOrderState(
        order_id=12,
        symbol="VIC",
        side="BUY",
        qty=200,
        limit_px=None,
        rho=1.0,
        arrival_ts=decision,
        decision_ts=decision,
        status="WORKING",
        research_mode=True,
        p_dec=mid,
        p_arr=mid,
        ceil_px=Decimal("300000"),
    )
    ctx = IntervalContext(
        t0=decision,
        t1=datetime(2026, 11, 16, 13, 4, 4, tzinfo=HCM),
        delta_v=5000,
        phase="CONT_PM",
        snap0=snap0,
        snap1=snap1,
        exec_at_price={Decimal("248100"): 200},
    )
    advance_order_on_interval(order, ctx, fee_rate=0.0015)
    assert order.filled_qty > 0
    assert order.p_dec == Decimal("248050")
    assert order.p_arr == Decimal("248050")
