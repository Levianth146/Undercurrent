"""BookIntegrityModule — FORMULAS §B5–§B13 on accepted CONT snapshots + 60s bars."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from undercurrent.analytics.alerts import (
    TrapExplanation,
    TrapLifecycle,
    alert_to_row,
    assign_trap_severity,
)
from undercurrent.analytics.book import (
    AMBIGUOUS_EXEC,
    B_CR_ASK,
    B_CR_BID,
    B_DEPTH_ASK_VND,
    B_DEPTH_BID_VND,
    B_OBI,
    B_OFI,
    B_SPREAD_TICKS,
    B_TAU_REC_ASK,
    B_TAU_REC_BID,
    B_THIN_BOOK,
    B_WOBI,
    B_ZCR_ASK,
    B_ZCR_BID,
    CENSORED_CAP,
    CENSORED_PHASE,
    BookLevel,
    BookParams,
    BookSide,
    BookSnapshot,
    PullEvent,
    WallRegistry,
    attribute_exec,
    book_interval_valid,
    book_params_from_cfg,
    cancel_ratio,
    cancellations_per_level,
    depth_shares,
    depth_vnd,
    detect_pull,
    is_l1_sweep,
    obi,
    ofi_l1_l3,
    removed_depth_per_level,
    spread_ticks,
    tau_lb,
    tau_pct90,
    thin_book,
    trap_fires,
    wobi,
)
from undercurrent.analytics.stats import DEGENERATE_BASELINE, robust_z
from undercurrent.bars.builder import BarRow
from undercurrent.engine.foreign_flow_module import is_equity_symbol
from undercurrent.market_rules import tick_size, ticks_between

HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def _tick_exchange(market: str) -> str:
    """Map bar/session market codes to tick-ladder exchange keys."""
    m = market.upper()
    if m in {"FU", "FUTURE", "FUTURE_INDEX", "HNX_DERIV"}:
        return "HNX_DERIV"
    return m


def _book_from_quote(q: Any) -> BookSnapshot | None:
    """L1–L3 from F002 quote/future row (`bid_px_1` …)."""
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
class _OpenSweep:
    side: BookSide
    t0: datetime
    d_pre: int
    recovered: bool = False
    tau_rec: float | None = None
    censor: str | None = None
    closed_at: datetime | None = None
    tau_lb_val: float | None = None


@dataclass
class _BarAcc:
    cancel_bid: int = 0
    cancel_ask: int = 0
    depth_bid_prev: int = 0
    depth_ask_prev: int = 0
    tau_lbs_bid: list[float] = field(default_factory=list)
    tau_lbs_ask: list[float] = field(default_factory=list)
    ambiguous_n: int = 0


@dataclass
class SymbolBState:
    last_snap: BookSnapshot | None = None
    last_ts: datetime | None = None
    last_px: float | None = None
    cum_vol: int | None = None
    cum_val: float | None = None
    walls: WallRegistry | None = None
    open_sweeps: list[_OpenSweep] = field(default_factory=list)
    traps: TrapLifecycle | None = None
    bar_acc: _BarAcc = field(default_factory=_BarAcc)
    pulls: list[tuple[int, PullEvent]] = field(default_factory=list)  # local_id, event
    cancel_at_wall: dict[tuple[BookSide, float], int] = field(default_factory=dict)
    cr_history_bid: list[float] = field(default_factory=list)
    cr_history_ask: list[float] = field(default_factory=list)
    last_thin_bid: bool = False
    last_thin_ask: bool = False
    last_zcr_bid: float | None = None
    last_zcr_ask: float | None = None


@dataclass
class BookIntegrityModule:
    """FORMULAS §B5–§B13 — snapshot + bar book integrity for one session."""

    session_date: date
    config_hash: str
    run_id: str
    analytics: dict[str, Any]
    level_size_baseline: Sequence[float] = field(default_factory=list)
    depth_baseline: Sequence[float] = field(default_factory=list)
    cancel_ratio_baseline_bid: Sequence[float] = field(default_factory=list)
    cancel_ratio_baseline_ask: Sequence[float] = field(default_factory=list)
    tau_baseline: Sequence[float] = field(default_factory=list)
    market_rules: dict[str, Any] | None = None
    _states: dict[str, SymbolBState] = field(default_factory=dict)
    metrics: list[dict[str, Any]] = field(default_factory=list)
    events: list[dict[str, Any]] = field(default_factory=list)
    alerts: list[dict[str, Any]] = field(default_factory=list)
    _next_event_id: int = 1
    _params: BookParams | None = None

    def params(self) -> BookParams:
        if self._params is None:
            self._params = book_params_from_cfg(dict(self.analytics.get("book") or {}))
        return self._params

    def _state(self, symbol: str) -> SymbolBState:
        st = self._states.get(symbol)
        if st is None:
            p = self.params()
            st = SymbolBState(
                walls=WallRegistry(
                    level_size_baseline=list(self.level_size_baseline),
                    params=p,
                ),
                traps=TrapLifecycle(cooldown_min=p.cooldown_min),
            )
            self._states[symbol] = st
        return st

    def _metric(
        self,
        *,
        ts: datetime,
        symbol: str,
        name: str,
        value: float | None,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.metrics.append(
            {
                "ts": ts,
                "symbol": symbol,
                "name": name,
                "value": value,
                "session_date": self.session_date,
                "details": details,
                "config_hash": self.config_hash,
            }
        )

    def _alloc_event(self) -> int:
        i = self._next_event_id
        self._next_event_id += 1
        return i

    def on_quote_frame(
        self,
        *,
        symbol: str,
        quote: Any,
        ts: datetime,
        phase: str,
        exchange: str = "HOSE",
    ) -> None:
        """Convenience: build BookSnapshot from F002 quote/future row."""
        snap = _book_from_quote(quote)
        if snap is None:
            return
        floor = float(getattr(quote, "floor_px", None) or 0.0)
        ceiling = float(getattr(quote, "ceil_px", None) or 1e12)
        cum_vol = getattr(quote, "cum_vol", None)
        cum_val = getattr(quote, "cum_val", None)
        last = getattr(quote, "last_px", None)
        last_f = float(last) if last is not None else None
        cum_val_f = float(cum_val) if cum_val is not None else None
        self.on_snapshot(
            symbol=symbol,
            snap=snap,
            ts=ts,
            phase=phase,
            cum_vol=int(cum_vol) if cum_vol is not None else None,
            cum_val=cum_val_f,
            last=last_f,
            floor=floor,
            ceiling=ceiling,
            exchange=exchange,
        )

    def on_snapshot(
        self,
        symbol: str,
        snap: BookSnapshot,
        *,
        ts: datetime,
        phase: str,
        cum_vol: int | None,
        cum_val: float | None,
        last: float | None,
        floor: float,
        ceiling: float,
        exchange: str = "HOSE",
        bronze_refs: list[dict[str, Any]] | None = None,
        prev_last: float | None = None,
    ) -> None:
        """FORMULAS §B5–§B9 on one accepted CONT snapshot interval."""
        ok, flags = book_interval_valid(snap, phase=phase)
        if not ok:
            return
        st = self._state(symbol)
        p = self.params()
        cfg = self.market_rules
        tick = float(
            tick_size(
                _tick_exchange(exchange),
                snap.bid[0].price if snap.bid else 0.0,
                config=cfg,
            )
        )

        # 1s metrics
        st_ticks = spread_ticks(snap, tick_size=tick)
        dv = depth_vnd(snap)
        self._metric(ts=ts, symbol=symbol, name=B_SPREAD_TICKS, value=st_ticks)
        if dv is not None:
            self._metric(ts=ts, symbol=symbol, name=B_DEPTH_BID_VND, value=dv[0])
            self._metric(ts=ts, symbol=symbol, name=B_DEPTH_ASK_VND, value=dv[1])
        self._metric(ts=ts, symbol=symbol, name=B_OBI, value=obi(snap))
        self._metric(ts=ts, symbol=symbol, name=B_WOBI, value=wobi(snap))

        prev = st.last_snap
        if prev is not None and st.last_ts is not None:
            self._metric(
                ts=ts,
                symbol=symbol,
                name=B_OFI,
                value=float(ofi_l1_l3(prev, snap)),
            )
            delta_vol = 0
            delta_val: float | None = None
            if cum_vol is not None and st.cum_vol is not None:
                delta_vol = max(0, cum_vol - st.cum_vol)
            if (
                delta_vol > 0
                and cum_val is not None
                and st.cum_val is not None
            ):
                delta_val = cum_val - st.cum_val
            pl = prev_last if prev_last is not None else st.last_px
            attr = attribute_exec(
                prev=prev,
                last_px=last if last is not None else (pl or 0.0),
                prev_last=pl if pl is not None else (last or 0.0),
                delta_vol=delta_vol,
                delta_val=delta_val,
                exchange=exchange,
                config=cfg,
            )
            rem_bid = removed_depth_per_level(prev, snap, side=BookSide.BID)
            rem_ask = removed_depth_per_level(prev, snap, side=BookSide.ASK)
            cancel_bid_m = cancellations_per_level(
                rem_bid, attr.exec_bid, ambiguous=attr.ambiguous
            )
            cancel_ask_m = cancellations_per_level(
                rem_ask, attr.exec_ask, ambiguous=attr.ambiguous
            )
            cb = sum(cancel_bid_m.values())
            ca = sum(cancel_ask_m.values())
            d_prev = depth_shares(prev)
            if d_prev is not None:
                st.bar_acc.depth_bid_prev += d_prev[0]
                st.bar_acc.depth_ask_prev += d_prev[1]
            st.bar_acc.cancel_bid += cb
            st.bar_acc.cancel_ask += ca
            if attr.ambiguous:
                st.bar_acc.ambiguous_n += 1
                flags = list(flags) + [AMBIGUOUS_EXEC]

            # Wall registry + pull
            assert st.walls is not None
            st.walls.on_snapshot(
                snap, ts=ts, exchange=exchange, floor=floor, ceiling=ceiling, config=cfg
            )
            for side, cancel_m in (
                (BookSide.BID, cancel_bid_m),
                (BookSide.ASK, cancel_ask_m),
            ):
                for price, cqty in cancel_m.items():
                    if cqty <= 0:
                        continue
                    key = (side, price)
                    st.cancel_at_wall[key] = st.cancel_at_wall.get(key, 0) + cqty
                    wall = st.walls.armed_wall(side, price)
                    if wall is None:
                        continue
                    best = snap.bid[0].price if side is BookSide.BID else snap.ask[0].price
                    dist1 = ticks_between(
                        _tick_exchange(exchange), price, best, config=cfg
                    )
                    pull = detect_pull(
                        wall=wall,
                        t1=ts,
                        cancel_sum=st.cancel_at_wall[key],
                        dist_t1=dist1,
                        params=p,
                    )
                    if pull is not None:
                        eid = self._alloc_event()
                        st.pulls.append((eid, pull))
                        self.events.append(
                            {
                                "event_id": eid,
                                "ts": ts,
                                "symbol": symbol,
                                "kind": "PULL",
                                "side": side.value,
                                "price": pull.price,
                                "qty": pull.qty,
                                "details": {
                                    "dt": pull.dt_seconds,
                                    "qty_vnd": pull.qty_vnd,
                                    "distance_ticks_before": pull.dist_t0,
                                    "distance_ticks_after": pull.dist_t1,
                                    "t0": pull.t0.isoformat(),
                                    "t1": pull.t1.isoformat(),
                                    "bronze_refs": bronze_refs or [],
                                },
                                "session_date": self.session_date,
                                "config_hash": self.config_hash,
                                "run_id": self.run_id,
                            }
                        )
                        st.cancel_at_wall.pop(key, None)

            # Sweeps
            for side, emap in (
                (BookSide.BID, attr.exec_bid),
                (BookSide.ASK, attr.exec_ask),
            ):
                if is_l1_sweep(prev, exec_map=emap, side=side):
                    d = depth_shares(prev)
                    if d is None:
                        continue
                    d_pre = d[0] if side is BookSide.BID else d[1]
                    st.open_sweeps.append(
                        _OpenSweep(side=side, t0=st.last_ts or ts, d_pre=d_pre)
                    )

        # Update open sweeps recovery / censor
        ds = depth_shares(snap)
        still_open: list[_OpenSweep] = []
        for sw in st.open_sweeps:
            if sw.closed_at is not None:
                continue
            elapsed = (ts - sw.t0).total_seconds()
            cur_d = 0
            if ds is not None:
                cur_d = ds[0] if sw.side is BookSide.BID else ds[1]
            recovered = cur_d >= p.resilience_recovery_frac * sw.d_pre
            censor = None
            if recovered:
                sw.recovered = True
                sw.tau_rec = elapsed
                sw.closed_at = ts
            elif elapsed >= p.resilience_censor_sec:
                censor = CENSORED_CAP
                sw.censor = censor
                sw.closed_at = ts
            sw.tau_lb_val = tau_lb(
                recovered=sw.recovered,
                tau_rec=sw.tau_rec,
                elapsed_sec=elapsed,
                censor=sw.censor,
                params=p,
            )
            if sw.closed_at is not None:
                eid = self._alloc_event()
                self.events.append(
                    {
                        "event_id": eid,
                        "ts": sw.closed_at,
                        "symbol": symbol,
                        "kind": "SWEEP",
                        "side": sw.side.value,
                        "price": None,
                        "qty": sw.d_pre,
                        "details": {
                            "tau_rec": sw.tau_rec,
                            "tau_lb": sw.tau_lb_val,
                            "tau_censor": sw.censor,
                            "bronze_refs": bronze_refs or [],
                        },
                        "session_date": self.session_date,
                        "config_hash": self.config_hash,
                        "run_id": self.run_id,
                    }
                )
                if sw.side is BookSide.BID:
                    st.bar_acc.tau_lbs_bid.append(float(sw.tau_lb_val))
                else:
                    st.bar_acc.tau_lbs_ask.append(float(sw.tau_lb_val))
            else:
                still_open.append(sw)
        st.open_sweeps = still_open

        if st.walls is not None and prev is None:
            st.walls.on_snapshot(
                snap, ts=ts, exchange=exchange, floor=floor, ceiling=ceiling, config=cfg
            )

        st.last_snap = snap
        st.last_ts = ts
        st.last_px = last
        st.cum_vol = cum_vol
        st.cum_val = cum_val

    def on_bar(
        self,
        symbol: str,
        bar_ts: datetime,
        *,
        phase: str = "CONT",
        bar: BarRow | None = None,
        ended_by_phase: bool = False,
    ) -> None:
        """FORMULAS §B7/§B9/§B10 then §B11–§B12 (equities only for traps)."""
        st = self._state(symbol)
        p = self.params()
        bl = dict(self.analytics.get("baseline") or {})
        rob = dict(self.analytics.get("robust") or {})
        n_min = int(bl.get("min_points", 30))
        mad_scale = float(rob.get("mad_scale", 1.4826))
        iqr_scale = float(rob.get("iqr_scale", 1.349))

        # Prefer live accumulators; fall back to BarRow cancel fields (degraded)
        cb, ca = st.bar_acc.cancel_bid, st.bar_acc.cancel_ask
        db, da = st.bar_acc.depth_bid_prev, st.bar_acc.depth_ask_prev
        if bar is not None and cb == 0 and ca == 0:
            cb = int(bar.cancel_bid or 0)
            ca = int(bar.cancel_ask or 0)
            # depth denom unknown from bar alone — skip CR if no snap acc
            if db == 0 and da == 0 and st.last_snap is not None:
                d = depth_shares(st.last_snap)
                if d is not None:
                    db, da = d

        cr_b = cancel_ratio(cancel_sum=cb, depth_prev_sum=db)
        cr_a = cancel_ratio(cancel_sum=ca, depth_prev_sum=da)
        self._metric(ts=bar_ts, symbol=symbol, name=B_CR_BID, value=cr_b)
        self._metric(ts=bar_ts, symbol=symbol, name=B_CR_ASK, value=cr_a)

        warmup: list[str] = []
        z_bid = z_ask = None
        flag_b = flag_a = None
        sample_b = list(self.cancel_ratio_baseline_bid)
        sample_a = list(self.cancel_ratio_baseline_ask)
        if len(sample_b) < n_min:
            warmup.append("WARMUP_SAME_SESSION")
            sample_b = sample_b + list(st.cr_history_bid)
        if len(sample_a) < n_min:
            if "WARMUP_SAME_SESSION" not in warmup:
                warmup.append("WARMUP_SAME_SESSION")
            sample_a = sample_a + list(st.cr_history_ask)

        if cr_b is not None:
            z_bid, flag_b = robust_z(
                cr_b, sample_b, n_min=n_min, mad_scale=mad_scale, iqr_scale=iqr_scale, eps=0.0
            )
            st.cr_history_bid.append(cr_b)
        if cr_a is not None:
            z_ask, flag_a = robust_z(
                cr_a, sample_a, n_min=n_min, mad_scale=mad_scale, iqr_scale=iqr_scale, eps=0.0
            )
            st.cr_history_ask.append(cr_a)
        for fl in (flag_b, flag_a):
            if fl and fl not in warmup:
                warmup.append(fl)

        self._metric(ts=bar_ts, symbol=symbol, name=B_ZCR_BID, value=z_bid)
        self._metric(ts=bar_ts, symbol=symbol, name=B_ZCR_ASK, value=z_ask)
        st.last_zcr_bid, st.last_zcr_ask = z_bid, z_ask

        # Thin book §B10 before traps §B13
        depth_total = None
        spread = None
        if st.last_snap is not None:
            dv = depth_vnd(st.last_snap)
            if dv is not None:
                depth_total = dv[0] + dv[1]
            tick = float(
                tick_size(
                    _tick_exchange(bar.market if bar is not None else "HOSE"),
                    st.last_snap.bid[0].price if st.last_snap.bid else 0.0,
                    config=self.market_rules,
                )
            )
            spread = spread_ticks(st.last_snap, tick_size=tick)
        thin = False
        if depth_total is not None and spread is not None:
            depth_bl = list(self.depth_baseline)
            if len(depth_bl) < n_min and st.last_snap is not None:
                if "WARMUP_SAME_SESSION" not in warmup:
                    warmup.append("WARMUP_SAME_SESSION")
                # same-session: use whatever baseline we have + current as weak
                depth_bl = depth_bl + [depth_total]
            thin = thin_book(
                depth_vnd_total=depth_total,
                depth_baseline=depth_bl,
                spread_ticks=spread,
                params=p,
            )
        # Per-side thin: use opposite-side depth fragility as total thin flag
        st.last_thin_bid = thin
        st.last_thin_ask = thin
        self._metric(
            ts=bar_ts,
            symbol=symbol,
            name=B_THIN_BOOK,
            value=1.0 if thin else 0.0,
            details={"warmup": list(warmup)},
        )

        # τ bar metrics = median of closed sweeps in bar
        def _med(xs: list[float]) -> float | None:
            if not xs:
                return None
            s = sorted(xs)
            mid = len(s) // 2
            if len(s) % 2:
                return s[mid]
            return (s[mid - 1] + s[mid]) / 2.0

        self._metric(
            ts=bar_ts, symbol=symbol, name=B_TAU_REC_BID, value=_med(st.bar_acc.tau_lbs_bid)
        )
        self._metric(
            ts=bar_ts, symbol=symbol, name=B_TAU_REC_ASK, value=_med(st.bar_acc.tau_lbs_ask)
        )

        if ended_by_phase or phase not in ("CONT", "continuous", ""):
            # censor open sweeps at phase end
            for sw in st.open_sweeps:
                if sw.closed_at is None:
                    elapsed = (bar_ts - sw.t0).total_seconds()
                    sw.censor = CENSORED_PHASE
                    sw.closed_at = bar_ts
                    sw.tau_lb_val = tau_lb(
                        recovered=False,
                        tau_rec=None,
                        elapsed_sec=elapsed,
                        censor=CENSORED_PHASE,
                        params=p,
                    )
            if st.traps is not None:
                st.traps.end_phase(ts=bar_ts)
                self._flush_traps(symbol, st)
            st.bar_acc = _BarAcc()
            return

        # §B11 traps — equities only
        if is_equity_symbol(symbol) and DEGENERATE_BASELINE not in warmup:
            window = timedelta(minutes=p.trap_window_min)
            t_lo = bar_ts - window
            for side, z_cr, thin_opp in (
                (BookSide.BID, z_bid, st.last_thin_ask),
                (BookSide.ASK, z_ask, st.last_thin_bid),
            ):
                pulls_side = [
                    (eid, pe)
                    for eid, pe in st.pulls
                    if pe.side is side and pe.t1 >= t_lo and pe.t1 <= bar_ts
                ]
                # latest same-side sweep τ_lb in window
                latest_tau = None
                latest_censor = None
                for ev in reversed(self.events):
                    if (
                        ev.get("symbol") == symbol
                        and ev.get("kind") == "SWEEP"
                        and ev.get("side") == side.value
                        and ev["ts"] >= t_lo
                        and ev["ts"] <= bar_ts
                    ):
                        det = ev.get("details") or {}
                        latest_tau = det.get("tau_lb")
                        latest_censor = det.get("tau_censor")
                        break
                pct90 = tau_pct90(self.tau_baseline)
                fire = trap_fires(pull_count=len(pulls_side), z_cr=z_cr, params=p)
                sev = assign_trap_severity(
                    warmup=warmup,
                    thin_book_opposite=thin_opp and fire,
                    tau_lb=float(latest_tau) if latest_tau is not None else None,
                    tau_pct90=pct90,
                    tau_censor=latest_censor,
                )
                # HIGH legs only matter when firing; severity for non-fire clear path unused
                if not fire:
                    sev = "WARN"
                elif "WARMUP_SAME_SESSION" in warmup:
                    sev = "INFO"
                else:
                    sev = assign_trap_severity(
                        warmup=warmup,
                        thin_book_opposite=thin_opp,
                        tau_lb=float(latest_tau) if latest_tau is not None else None,
                        tau_pct90=pct90,
                        tau_censor=latest_censor,
                    )
                exp = TrapExplanation(
                    side=side.value,
                    z_cr=z_cr,
                    pull_count_5m=len(pulls_side),
                    pull_event_ids=[eid for eid, _ in pulls_side],
                    thin_book_opposite=thin_opp,
                    tau_lb=float(latest_tau) if latest_tau is not None else None,
                    tau_censor=latest_censor,
                    tau_pct90=pct90,
                    baseline_n=len(sample_b if side is BookSide.BID else sample_a),
                    baseline_window=(
                        "WARMUP_SAME_SESSION"
                        if "WARMUP_SAME_SESSION" in warmup
                        else "slot_prior_sessions"
                    ),
                    data_time_hcm=bar_ts.astimezone(HCM).isoformat(),
                    quality_flags=[],
                    warmup=list(warmup),
                )
                assert st.traps is not None
                st.traps.on_bar(
                    side=side, fire=fire, ts=bar_ts, explanation=exp, severity=sev
                )
            assert st.traps is not None
            st.traps.cross_link_opposites()
            self._flush_traps(symbol, st)

        st.bar_acc = _BarAcc()

    def _flush_traps(self, symbol: str, st: SymbolBState) -> None:
        assert st.traps is not None
        rows = [
            alert_to_row(
                a,
                symbol=symbol,
                session_date=self.session_date,
                run_id=self.run_id,
                config_hash=self.config_hash,
                module="B",
            )
            for a in st.traps.export()
        ]
        # Replace symbol's rows in self.alerts (lifecycle mutates in place)
        self.alerts = [r for r in self.alerts if r.get("symbol") != symbol] + rows

    def process_bars(self, bars: Sequence[BarRow]) -> None:
        """Bar-close path after snapshots (or degraded BarRow-only)."""
        for bar in bars:
            if bar.bar_sec != 60:
                continue
            self.on_bar(bar.symbol, bar.bar_end, bar=bar)

    def end_session_phase(self, *, ts: datetime) -> None:
        for sym, _st in self._states.items():
            self.on_bar(sym, ts, ended_by_phase=True)
