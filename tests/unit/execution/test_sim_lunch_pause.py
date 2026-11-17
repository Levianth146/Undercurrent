"""FORMULAS §S1 — sim pauses over lunch; PARTIAL_EOD only after last CONT / ATC."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from undercurrent.engine.sim_execution_module import SimExecutionModule
from undercurrent.execution.simulator import SimOrderState, snap_from_levels

HCM = ZoneInfo("Asia/Ho_Chi_Minh")


class _Q:
    def __init__(
        self,
        *,
        cum_vol: int,
        last_px: float,
        bid: float = 247900.0,
        ask: float = 248100.0,
        bq: int = 100,
        aq: int = 500,
    ) -> None:
        self.cum_vol = cum_vol
        self.last_px = last_px
        self.bid_px_1, self.bid_qty_1 = bid, bq
        self.bid_px_2 = self.bid_qty_2 = None
        self.bid_px_3 = self.bid_qty_3 = None
        self.ask_px_1, self.ask_qty_1 = ask, aq
        self.ask_px_2 = self.ask_qty_2 = None
        self.ask_px_3 = self.ask_qty_3 = None


def test_lunch_pause_keeps_pm_arrival_working() -> None:
    """PM arrival must survive CONT_AM→BREAK; fill in CONT_PM; finalize at ATC."""
    mod = SimExecutionModule(rho_portfolio=1.0, fee_rate=0.0015)
    arrival = datetime(2026, 11, 16, 13, 4, 0, tzinfo=HCM)
    order = SimOrderState(
        order_id=42,
        symbol="VIC",
        side="BUY",
        qty=200,
        limit_px=None,
        rho=1.0,
        arrival_ts=arrival,
        status="WORKING",
        research_mode=False,
        gate_overall="PASS",
        ceil_px=Decimal("300000"),
        reserve_cash_vnd=Decimal("50000000"),
        reserve_initial_cash=Decimal("50000000"),
    )
    mod.register(order)

    # Morning CONT frames (order not yet arrived — no fills)
    mod.on_quote_frame(
        symbol="VIC",
        quote=_Q(cum_vol=1000, last_px=248000),
        ts=datetime(2026, 11, 16, 11, 29, 0, tzinfo=HCM),
        phase="CONT_AM",
    )
    mod.on_quote_frame(
        symbol="VIC",
        quote=_Q(cum_vol=2000, last_px=248000),
        ts=datetime(2026, 11, 16, 11, 29, 30, tzinfo=HCM),
        phase="CONT_AM",
    )
    # Leave CONT → BREAK (lunch): must NOT PARTIAL_EOD
    mod.on_quote_frame(
        symbol="VIC",
        quote=_Q(cum_vol=2000, last_px=248000),
        ts=datetime(2026, 11, 16, 11, 30, 0, tzinfo=HCM),
        phase="BREAK",
    )
    assert order.status == "WORKING"
    assert order.filled_qty == 0

    # Afternoon CONT: arrive and fill
    mod.on_quote_frame(
        symbol="VIC",
        quote=_Q(cum_vol=5000, last_px=248000, aq=500),
        ts=datetime(2026, 11, 16, 13, 5, 0, tzinfo=HCM),
        phase="CONT_PM",
    )
    mod.on_quote_frame(
        symbol="VIC",
        quote=_Q(cum_vol=15000, last_px=248000, aq=300),
        ts=datetime(2026, 11, 16, 13, 6, 0, tzinfo=HCM),
        phase="CONT_PM",
    )
    assert order.filled_qty > 0 or order.status == "FILLED"

    # Leave CONT_PM → ATC: remaining WORKING → PARTIAL_EOD
    if order.status == "WORKING":
        mod.on_quote_frame(
            symbol="VIC",
            quote=_Q(cum_vol=15000, last_px=248000),
            ts=datetime(2026, 11, 16, 14, 30, 0, tzinfo=HCM),
            phase="ATC",
        )
        assert order.status == "PARTIAL_EOD"
    assert order.status in {"FILLED", "PARTIAL_EOD"}
    assert order.order_id in mod.tca_by_order or order.filled_qty > 0


def test_end_session_phase_break_pauses_only() -> None:
    mod = SimExecutionModule()
    o = SimOrderState(
        order_id=1,
        symbol="VIC",
        side="BUY",
        qty=100,
        limit_px=None,
        rho=0.1,
        arrival_ts=datetime(2026, 11, 16, 10, 0, tzinfo=HCM),
        status="WORKING",
        research_mode=False,
        gate_overall="PASS",
    )
    mod.register(o)
    snap = snap_from_levels(bid=[(100.0, 10)], ask=[(101.0, 10)])
    from undercurrent.engine.sim_execution_module import _PrevFrame

    mod._prev["VIC"] = _PrevFrame(
        ts=datetime(2026, 11, 16, 11, 29, tzinfo=HCM),
        cum_vol=1,
        snap=snap,
        phase="CONT_AM",
    )
    mod._in_cont = True
    mod.end_session_phase(
        ts=datetime(2026, 11, 16, 11, 30, tzinfo=HCM), phase="BREAK"
    )
    assert o.status == "WORKING"
    assert mod._prev == {}
    assert mod._in_cont is False
