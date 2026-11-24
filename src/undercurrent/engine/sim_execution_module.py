"""Advance WORKING sim orders on accepted equity CONT intervals (F007 / FORMULAS §S1)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from undercurrent.analytics.book import BookLevel, BookSnapshot
from undercurrent.engine.foreign_flow_module import is_equity_symbol
from undercurrent.execution.simulator import (
    IntervalContext,
    PullWindow,
    SimOrderState,
    advance_order_on_interval,
    allocate_user_orders,
    delta_v_market,
    end_session,
    finalize_phantom_split,
    mid_from_book,
    pull_windows_from_events,
)
from undercurrent.execution.tca import build_tca, tca_to_dict
from undercurrent.market_rules import is_continuous_phase
from undercurrent.risk.portfolio import SimPortfolioProvider


def _book_from_quote(q: Any) -> BookSnapshot | None:
    bids: list[BookLevel] = []
    asks: list[BookLevel] = []
    for i in range(1, 4):
        bp = getattr(q, f"bid_px_{i}", None)
        bq = getattr(q, f"bid_qty_{i}", None)
        ap = getattr(q, f"ask_px_{i}", None)
        aq = getattr(q, f"ask_qty_{i}", None)
        if bp is not None and bq is not None:
            bids.append(BookLevel(float(bp), int(bq)))
        if ap is not None and aq is not None:
            asks.append(BookLevel(float(ap), int(aq)))
    if not bids and not asks:
        return None
    return BookSnapshot(bid=bids, ask=asks)


@dataclass
class _PrevFrame:
    ts: datetime
    cum_vol: int
    snap: BookSnapshot
    phase: str


@dataclass
class SimExecutionModule:
    """In-memory WORKING-order advancement for REPLAY/LIVE engine hooks."""

    rho_portfolio: float = 0.10
    fee_rate: float = 0.0015
    tax_rate: float = 0.001
    portfolio: SimPortfolioProvider | None = None
    portfolio_id: int = 0  # risk.portfolio.portfolio_id (BIGINT); 0 = unset
    orders: dict[int, SimOrderState] = field(default_factory=dict)
    fills_log: list[tuple[int, Any]] = field(default_factory=list)
    snapshots: list[dict[str, Any]] = field(default_factory=list)
    tca_by_order: dict[int, dict[str, Any]] = field(default_factory=dict)
    _prev: dict[str, _PrevFrame] = field(default_factory=dict)
    _in_cont: bool = False
    _last_mark_minute: tuple[int, int, int, int] | None = None
    _last_prices: dict[str, Decimal] = field(default_factory=dict)
    _last_mids: dict[str, Decimal] = field(default_factory=dict)
    _fill_counts: dict[int, int] = field(default_factory=dict)
    # (symbol, side) → accumulating ρ_portfolio credit across CONT intervals
    _rho_port_credit: dict[tuple[str, str], float] = field(default_factory=dict)
    pull_windows: list[PullWindow] = field(default_factory=list)

    def set_pull_events(self, events: list[dict[str, Any]]) -> None:
        """Load F005 §B8 PULL windows for phantom split (call before TCA write)."""
        self.pull_windows = pull_windows_from_events(events)

    def rewrite_all_tca(self) -> None:
        """Recompute TCA for terminal orders after pull windows are set."""
        self.tca_by_order.clear()
        for o in self.orders.values():
            if o.status in {"FILLED", "PARTIAL_EOD"}:
                self._write_tca(o, status=o.status)

    def register(self, order: SimOrderState) -> None:
        self.orders[order.order_id] = order
        self._fill_counts[order.order_id] = len(order.fills)

    def on_quote_frame(
        self,
        *,
        symbol: str,
        quote: Any,
        ts: datetime,
        phase: str,
    ) -> None:
        if not is_equity_symbol(symbol):
            return
        cont = is_continuous_phase(phase)
        if self._in_cont and not cont:
            # §S1: pause over BREAK (lunch); finalize on ATC / non-BREAK exit
            self.end_session_phase(ts=ts, phase=phase)
        snap = _book_from_quote(quote)
        cum = int(getattr(quote, "cum_vol", 0) or 0)
        last_px = getattr(quote, "last_px", None)
        if last_px is not None:
            self._last_prices[symbol] = Decimal(str(last_px))
        if cont and snap is not None:
            prev = self._prev.get(symbol)
            self._capture_benchmark_mids(symbol=symbol, prev=prev, ts=ts, snap=snap)
            if prev is not None:
                self._advance_interval(
                    symbol=symbol,
                    prev=prev,
                    ts=ts,
                    cum=cum,
                    snap=snap,
                    phase=phase,
                )
            self._last_mids[symbol] = mid_from_book(snap)
            self._prev[symbol] = _PrevFrame(ts=ts, cum_vol=cum, snap=snap, phase=phase)
        self._in_cont = cont
        self._maybe_mark(ts)

    def _capture_benchmark_mids(
        self,
        *,
        symbol: str,
        prev: _PrevFrame | None,
        ts: datetime,
        snap: BookSnapshot,
    ) -> None:
        """FORMULAS §S3 — set P_dec/P_arr from accepted book mid at decision/arrival."""
        mid_now = mid_from_book(snap)
        mid_prev = mid_from_book(prev.snap) if prev is not None else mid_now
        for o in self.orders.values():
            if o.symbol != symbol:
                continue
            dec_ts = o.decision_ts or o.arrival_ts
            if o.p_dec is None and dec_ts is not None and dec_ts <= ts:
                if prev is not None and prev.ts <= dec_ts:
                    o.p_dec = mid_prev
                else:
                    o.p_dec = mid_now if prev is None else mid_prev
            if o.p_arr is None and o.arrival_ts <= ts:
                if prev is not None and prev.ts <= o.arrival_ts:
                    o.p_arr = mid_prev
                else:
                    o.p_arr = mid_now if prev is None else mid_prev

    def _advance_interval(
        self,
        *,
        symbol: str,
        prev: _PrevFrame,
        ts: datetime,
        cum: int,
        snap: BookSnapshot,
        phase: str,
    ) -> None:
        # Only advance orders whose arrival is ≤ interval start (no look-ahead)
        working = [
            o
            for o in self.orders.values()
            if o.symbol == symbol
            and o.status == "WORKING"
            and o.arrival_ts <= prev.ts
            and o.arrival_ts <= ts
        ]
        if not working:
            return
        dv = delta_v_market(cum0=prev.cum_vol, cum1=cum)
        ctx = IntervalContext(
            t0=prev.ts,
            t1=ts,
            delta_v=dv,
            phase=phase,
            snap0=prev.snap,
            snap1=snap,
            exec_at_price={},
        )
        users = [o for o in working if not o.research_mode]
        research = [o for o in working if o.research_mode]
        for side in ("BUY", "SELL"):
            side_orders = [o for o in users if o.side == side]
            if side_orders:
                key = (symbol, side)
                cred = self._rho_port_credit.get(key, 0.0)
                _, cred = allocate_user_orders(
                    side_orders,
                    ctx,
                    rho_portfolio=self.rho_portfolio,
                    fee_rate=self.fee_rate,
                    tax_rate=self.tax_rate if side == "SELL" else 0.0,
                    portfolio_credit=cred,
                )
                self._rho_port_credit[key] = cred
        for o in research:
            advance_order_on_interval(
                o,
                ctx,
                fee_rate=self.fee_rate,
                tax_rate=self.tax_rate if o.side == "SELL" else 0.0,
                pool=None,
            )
        for o in working:
            self._sync_new_fills(o)

    def _forecast_from_order(self, order: SimOrderState) -> tuple[float, float]:
        """FORMULAS §S3 — TCA forecast band = pretrade impact_bps [κ=0.5, κ=1.0]."""
        band = order.forecast_impact_bps
        if band is None:
            return (0.0, 0.0)
        return (float(band[0]), float(band[1]))

    def _write_tca(
        self, order: SimOrderState, *, status: Literal["FILLED", "PARTIAL_EOD"]
    ) -> None:
        if order.order_id in self.tca_by_order:
            return
        finalize_phantom_split(order, self.pull_windows)
        # FORMULAS §S3 — P_dec/P_arr are book mids; never last_px / bid1
        p_end = self._last_mids.get(order.symbol) or self._last_prices.get(
            order.symbol, Decimal(0)
        )
        if p_end <= 0 and order.fills:
            p_end = order.fills[0].px
        p_dec = order.p_dec if order.p_dec is not None and order.p_dec > 0 else p_end
        p_arr = order.p_arr if order.p_arr is not None and order.p_arr > 0 else p_dec
        tca = build_tca(
            side=order.side,
            qty=order.qty,
            fills=order.fills,
            p_dec=p_dec,
            p_arr=p_arr,
            p_end=p_end,
            status=status,
            phantom_refused_qty=order.phantom_refused_qty,
            phantom_refused_vnd=order.phantom_refused_vnd,
            refused_at_pull_qty=order.refused_at_pull_qty,
            refused_at_pull_vnd=order.refused_at_pull_vnd,
            refused_cancel_qty=order.refused_cancel_qty,
            refused_cancel_vnd=order.refused_cancel_vnd,
            forecast_impact_bps=self._forecast_from_order(order),
        )
        self.tca_by_order[order.order_id] = tca_to_dict(tca)

    def _sync_new_fills(self, order: SimOrderState) -> None:
        prev_n = self._fill_counts.get(order.order_id, 0)
        if len(order.fills) <= prev_n:
            if order.status in {"FILLED", "PARTIAL_EOD", "CANCELLED"} and self.portfolio:
                self.portfolio.release(order.order_id)
            if order.status in {"FILLED", "PARTIAL_EOD"}:
                self._write_tca(order, status=order.status)
            return
        for sl in order.fills[prev_n:]:
            self.fills_log.append((order.order_id, sl))
            if self.portfolio is not None:
                notional = sl.px * Decimal(sl.qty)
                if order.side == "BUY":
                    self.portfolio.on_fill_buy(
                        order_id=order.order_id,
                        symbol=order.symbol,
                        qty=sl.qty,
                        notional=notional,
                        fee=sl.fee_vnd,
                        reserve_remaining=order.reserve_cash_vnd,
                        trade_ts=sl.ts,
                    )
                else:
                    self.portfolio.on_fill_sell(
                        order_id=order.order_id,
                        symbol=order.symbol,
                        qty=sl.qty,
                        notional=notional,
                        fee_and_tax=sl.fee_vnd,
                        reserve_remaining=order.reserve_qty,
                        trade_ts=sl.ts,
                    )
        self._fill_counts[order.order_id] = len(order.fills)
        if order.status in {"FILLED", "PARTIAL_EOD", "CANCELLED"} and self.portfolio:
            self.portfolio.release(order.order_id)
        if order.status in {"FILLED", "PARTIAL_EOD"}:
            self._write_tca(order, status=order.status)

    def end_session_phase(
        self,
        *,
        ts: datetime,
        phase: str | None = None,
        finalize: bool | None = None,
    ) -> None:
        """FORMULAS §S1 — pause over lunch; PARTIAL_EOD only at last CONT / EOD.

        BREAK → clear interval state, keep WORKING.
        ATC / explicit finalize=True → WORKING → PARTIAL_EOD + TCA.
        """
        _ = ts
        if finalize is None:
            finalize = phase is not None and phase != "BREAK"
        if finalize:
            for o in list(self.orders.values()):
                if o.status == "WORKING":
                    end_session(o)
                    if self.portfolio is not None:
                        self.portfolio.release(o.order_id)
                if o.status in {"FILLED", "PARTIAL_EOD"}:
                    self._write_tca(o, status=o.status)
        self._prev.clear()
        self._in_cont = False

    def _maybe_mark(self, ts: datetime) -> None:
        if self.portfolio is None or self.portfolio_id <= 0:
            return
        key = (ts.year, ts.month, ts.day, ts.hour * 60 + ts.minute)
        if self._last_mark_minute == key:
            return
        self._last_mark_minute = key
        snap = self.portfolio.mark(
            ts, self._last_prices, portfolio_id=self.portfolio_id
        )
        self.snapshots.append(snap)


__all__ = ["SimExecutionModule"]
