"""VIC 10 bn worked-example scaffold — phantom wall + forecast compare."""

from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from undercurrent.execution.simulator import (
    IntervalContext,
    SimOrderState,
    advance_order_on_interval,
    end_session,
    snap_from_levels,
)
from undercurrent.execution.tca import OPEN_LOOP_BIAS_NOTE, build_tca

HCM = ZoneInfo("Asia/Ho_Chi_Minh")
FORECAST = (16.18, 30.34)


def test_vic_phantom_around_pull_and_tca_note() -> None:
    # Hand fixture mirroring pull 2464 wall vanish
    snap0 = snap_from_levels(
        bid=[(247900.0, 100)],
        ask=[(248100.0, 200), (248200.0, 400), (248300.0, 6900)],
    )
    # Keep amax ≥ 248300 so the vanished wall is absent-*inside*-window (§B6)
    snap1 = snap_from_levels(
        bid=[(247900.0, 100)],
        ask=[(248100.0, 200), (248200.0, 400), (248400.0, 50)],
    )
    decision = datetime(2026, 11, 16, 13, 4, 3, 386000, tzinfo=HCM)
    order = SimOrderState(
        order_id=1,
        symbol="VIC",
        side="BUY",
        qty=40000,  # ~10bn at ~250k — lot rounded demo qty
        limit_px=None,
        rho=1.0,  # full ΔV room so phantom wall is fully counted
        arrival_ts=decision,
        status="WORKING",
        research_mode=True,
        ceil_px=Decimal("300000"),
    )
    ctx = IntervalContext(
        t0=decision,
        t1=datetime(2026, 11, 16, 13, 4, 37, tzinfo=HCM),
        delta_v=50000,
        phase="CONT_PM",
        snap0=snap0,
        snap1=snap1,
        exec_at_price={},
        bronze_ref="neo:stockInfo:vic",
        payload_hash="deadbeef",
    )
    advance_order_on_interval(order, ctx, fee_rate=0.0015)
    assert order.phantom_refused_qty >= 6900
    end_session(order)
    mid = Decimal("248000")
    tca = build_tca(
        side="BUY",
        qty=order.qty,
        fills=order.fills,
        p_dec=mid,
        p_arr=mid,
        p_end=mid,
        status="PARTIAL_EOD",
        phantom_refused_qty=order.phantom_refused_qty,
        phantom_refused_vnd=order.phantom_refused_vnd,
        forecast_impact_bps=FORECAST,
    )
    assert tca.open_loop_bias_note == OPEN_LOOP_BIAS_NOTE
    assert tca.forecast_impact_bps == FORECAST
    assert tca.tca_hash
    # second build identical
    tca2 = build_tca(
        side="BUY",
        qty=order.qty,
        fills=order.fills,
        p_dec=mid,
        p_arr=mid,
        p_end=mid,
        status="PARTIAL_EOD",
        phantom_refused_qty=order.phantom_refused_qty,
        phantom_refused_vnd=order.phantom_refused_vnd,
        forecast_impact_bps=FORECAST,
    )
    assert tca.tca_hash == tca2.tca_hash
