"""BookIntegrityModule — FORMULAS §B5–§B13 on accepted CONT snapshots + 60s bars."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from undercurrent.analytics.alerts import (
    Severity,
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
    B_PULL_COUNT_ASK,
    B_PULL_COUNT_BID,
    B_SPREAD_TICKS,
    B_TAU_REC_ASK,
    B_TAU_REC_BID,
    B_THIN_BOOK,
    B_WOBI,
    B_ZCR_ASK,
    B_ZCR_BID,
    CENSORED_CAP,
    CENSORED_PHASE,
    STALE_BOOK,
    WARMUP_SAME_SESSION,
    BookLevel,
    BookParams,
    BookSide,
    BookSnapshot,
    MultiLevelPullEvent,
    PullEvent,
    RepriceEvent,
    VirtualBookState,
    WallRegistry,
    WallState,
    book_interval_valid,
    book_params_from_cfg,
    cancel_ratio,
    cancellations_per_level,
    classify_reprice,
    confirm_window_sec,
    depth_shares,
    depth_vnd,
    detect_multi_level_pull,
    detect_pull,
    is_aggressor_echo,
    is_stale_book_reversion,
    is_sweep,
    level_qty_in_window,
    level_restored,
    net_cancel,
    obi,
    ofi_l1_l3,
    pull_confirmed,
    removed_depth_per_level,
    reprice_dest_confirmed,
    retreated_qty_at,
    snap_level_qtys,
    spread_ticks,
    sweep_pre_ref,
    sweep_recovered,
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
    m = market.upper()
    if m in {"FU", "FUTURE", "FUTURE_INDEX", "HNX_DERIV"}:
        return "HNX_DERIV"
    return m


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


def parse_bronze_ref(ref: str | None) -> dict[str, Any] | None:
    """``filename:seq`` → ``{file, seq}``."""
    if not ref or ":" not in str(ref):
        return None
    file_part, _, seq_s = str(ref).rpartition(":")
    try:
        return {"file": file_part, "seq": int(seq_s)}
    except ValueError:
        return {"file": file_part, "seq": seq_s}


@dataclass
class _OpenSweep:
    side: BookSide
    t0: datetime  # sweep completing time t (recovery on u > t)
    s_pre: float
    q_pre: int
    price: float
    tick: float
    bronze_refs: list[dict[str, Any]]
    recovered: bool = False
    tau_rec: float | None = None
    censor: str | None = None
    closed_at: datetime | None = None
    tau_lb_val: float | None = None


@dataclass
class _PendingPull:
    wall: WallState
    t1: datetime
    q_t1: int
    dist_t1: int
    net_cancel_qty: int
    bronze_refs: list[dict[str, Any]]
    at_touch: bool = False
    retreated_qty: int = 0
    confirm_deadline: datetime | None = None
    last_qty: int | None = None  # distinct-state tracker during confirm
    restored: bool = False


@dataclass
class _PendingReprice:
    wall: WallState
    event: RepriceEvent
    bronze_refs: list[dict[str, Any]]
    confirm_deadline: datetime | None = None
    last_src_qty: int | None = None
    last_dest_qty: int | None = None
    restored: bool = False
    dest_ok: bool = False


@dataclass
class _LevelDropObs:
    ts: datetime
    side: BookSide
    price: float
    q0: int
    gross_drop: int
    armed: bool
    age_ok: bool = False


@dataclass
class _PendingMulti:
    event: MultiLevelPullEvent
    # (price, q_t1) for restore checks
    level_q_t1: list[tuple[float, int]]
    bronze_refs: list[dict[str, Any]]
    confirm_deadline: datetime
    last_qty: dict[float, int] = field(default_factory=dict)
    restored: bool = False


@dataclass
class _Lookahead:
    snap: BookSnapshot
    ts: datetime
    phase: str
    cum_vol: int | None
    cum_val: float | None
    last: float | None
    floor: float
    ceiling: float
    exchange: str
    bronze_ref: dict[str, Any] | None
    bronze_refs: list[dict[str, Any]] | None
    prev_last: float | None


@dataclass
class _BarAcc:

    cancel_bid: int = 0
    cancel_ask: int = 0
    depth_bid_prev: int = 0
    depth_ask_prev: int = 0
    ofi_sum: int = 0
    tau_lbs_bid: list[float] = field(default_factory=list)
    tau_lbs_ask: list[float] = field(default_factory=list)
    pull_count_bid: int = 0
    pull_count_ask: int = 0
    ambiguous_n: int = 0
    last_spread: float | None = None
    last_depth_bid_vnd: float | None = None
    last_depth_ask_vnd: float | None = None
    last_obi: float | None = None
    last_wobi: float | None = None


@dataclass
class SymbolBState:
    last_snap: BookSnapshot | None = None
    last_ts: datetime | None = None
    last_px: float | None = None
    last_bronze: dict[str, Any] | None = None
    cum_vol: int | None = None
    cum_val: float | None = None
    walls: WallRegistry | None = None
    open_sweeps: list[_OpenSweep] = field(default_factory=list)
    traps: TrapLifecycle | None = None
    bar_acc: _BarAcc = field(default_factory=_BarAcc)
    pulls: list[tuple[int, PullEvent]] = field(default_factory=list)
    exec_at_wall: dict[tuple[BookSide, float], int] = field(default_factory=dict)
    pending_pulls: list[_PendingPull] = field(default_factory=list)
    pending_reprices: list[_PendingReprice] = field(default_factory=list)
    pending_multis: list[_PendingMulti] = field(default_factory=list)
    # Latch: once a PULL/REPRICE is emitted for (side, price, wall.t0), do not re-emit
    # until a new wall arms (new t0) at that level.
    emitted_pull_keys: set[tuple[BookSide, float, datetime]] = field(default_factory=set)
    emitted_reprice_keys: set[tuple[BookSide, float, datetime]] = field(
        default_factory=set
    )
    recent_level_drops: list[_LevelDropObs] = field(default_factory=list)
    emitted_multi_keys: set[tuple[BookSide, tuple[float, ...]]] = field(
        default_factory=set
    )
    # Recent executions for aggressor-echo guard: (ts, price, qty)
    recent_execs: list[tuple[datetime, float, int]] = field(default_factory=list)
    echo_suppressed_n: int = 0
    level_shift_suppressed_n: int = 0
    qty_cap_violations_n: int = 0
    # Recent top-3 (ts, side, price, qty) for qty-max invariant + continuous age.
    recent_top3_qty: list[tuple[datetime, BookSide, float, int]] = field(
        default_factory=list
    )
    # Continuous-presence start while qty ≥ need (side, price, need_qty) → first_ts.
    level_ge_qty_since: dict[tuple[BookSide, float, int], datetime] = field(
        default_factory=dict
    )
    # Recent top-3 qty by side for LEVEL_SHIFT Σ at cluster start.
    # (ts, side, {price: qty})
    top3_qty_hist: list[tuple[datetime, BookSide, dict[float, int]]] = field(
        default_factory=list
    )
    # Prices excluded from MULTI after LEVEL_SHIFT_SUPPRESSED (until ts).
    level_shift_quarantine: dict[tuple[BookSide, float], datetime] = field(
        default_factory=dict
    )
    stale_book_n: int = 0
    virtual_book: VirtualBookState = field(default_factory=VirtualBookState)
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
    level_size_by_symbol: dict[str, Sequence[float]] = field(default_factory=dict)
    prior_level_size_sessions: int = 0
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
    _lookahead: dict[str, _Lookahead] = field(default_factory=dict)

    def params(self) -> BookParams:
        if self._params is None:
            self._params = book_params_from_cfg(dict(self.analytics.get("book") or {}))
        return self._params

    def _init_walls(self, symbol: str) -> WallRegistry:
        """§B8 level-size baseline: ≥5 prior sessions → prior; else same-session warm-up."""
        p = self.params()
        prior = list(self.level_size_by_symbol.get(symbol) or self.level_size_baseline)
        use_prior = (
            self.prior_level_size_sessions >= 5
            and len(prior) >= p.level_size_min_points
        )
        if use_prior:
            return WallRegistry(
                level_size_baseline=list(prior),
                params=p,
                level_size_warmup=False,
                level_size_seen=len(prior),
            )
        return WallRegistry(
            level_size_baseline=[],
            params=p,
            level_size_warmup=True,
            level_size_seen=0,
        )

    def _state(self, symbol: str) -> SymbolBState:
        st = self._states.get(symbol)
        if st is None:
            p = self.params()
            st = SymbolBState(
                walls=self._init_walls(symbol),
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
        """Persist only via bar path — 1-minute rows in ``analytics.metric``."""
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

    def event_counts(self) -> dict[str, int]:
        """Counts by ``kind:side`` for dry-run / sanity line."""
        out: dict[str, int] = {}
        for e in self.events:
            key = f"{e.get('kind')}:{e.get('side')}"
            out[key] = out.get(key, 0) + 1
        return out

    def summary_line(self) -> str:
        counts = self.event_counts()
        parts = ",".join(f"{k}={v}" for k, v in sorted(counts.items())) or "-"
        stale_n = sum(self.stale_book_counts().values())
        return (
            f"module_b_sanity metrics={len(self.metrics)} events={len(self.events)} "
            f"alerts={len(self.alerts)} by_kind_side=[{parts}] "
            f"{STALE_BOOK}={stale_n}"
        )

    def pull_diagnostics(self) -> list[dict[str, Any]]:
        """Per-symbol 0-pull reasons + wall candidate counts (report)."""
        rows: list[dict[str, Any]] = []
        for sym, st in sorted(self._states.items()):
            if not is_equity_symbol(sym):
                continue
            walls = st.walls
            n_pull_b = sum(1 for _, pe in st.pulls if pe.side is BookSide.BID)
            n_pull_a = sum(1 for _, pe in st.pulls if pe.side is BookSide.ASK)
            echo_n = st.echo_suppressed_n + (
                int(walls.echo_suppressed_n) if walls is not None else 0
            )
            rows.append(
                {
                    "symbol": sym,
                    "pulls_bid": n_pull_b,
                    "pulls_ask": n_pull_a,
                    "wall_candidates_bid": walls.armed_ever_bid if walls else 0,
                    "wall_candidates_ask": walls.armed_ever_ask if walls else 0,
                    "why_bid": (
                        walls.pull_absence_reason(side=BookSide.BID, pull_count=n_pull_b)
                        if walls
                        else "no baseline yet"
                    ),
                    "why_ask": (
                        walls.pull_absence_reason(side=BookSide.ASK, pull_count=n_pull_a)
                        if walls
                        else "no baseline yet"
                    ),
                    "stale_book": st.stale_book_n,
                    "ECHO_SUPPRESSED": echo_n,
                    "LEVEL_SHIFT_SUPPRESSED": st.level_shift_suppressed_n,
                    "QTY_CAP_VIOLATIONS": st.qty_cap_violations_n,
                }
            )
        return rows

    @staticmethod
    def _recent_max_qty(
        st: SymbolBState,
        *,
        side: BookSide,
        price: float,
        lookback: int,
    ) -> int | None:
        """Max displayed top-3 qty at (side, price) over the last N recorded frames."""
        if lookback <= 0:
            return None
        # recent_top3_qty is append-only; take last lookback * 6 entries then filter
        tail = st.recent_top3_qty[-(lookback * 6) :]
        mx: int | None = None
        # Collect unique frame timestamps from the end
        frames: list[datetime] = []
        for ts, _s, _p, _q in reversed(tail):
            if not frames or frames[-1] != ts:
                frames.append(ts)
            if len(frames) >= lookback:
                break
        if not frames:
            return None
        oldest = frames[-1]
        for ts, s, px, q in tail:
            if ts < oldest or s is not side or float(px) != float(price):
                continue
            mx = int(q) if mx is None else max(mx, int(q))
        return mx

    @staticmethod
    def _cap_qty(
        st: SymbolBState,
        *,
        side: BookSide,
        price: float,
        qty: int,
        lookback: int,
    ) -> int:
        """Clamp qty to recent displayed max (leave/re-enter must not accumulate)."""
        mx = BookIntegrityModule._recent_max_qty(
            st, side=side, price=price, lookback=lookback
        )
        if mx is None:
            return int(qty)
        return min(int(qty), int(mx))

    @staticmethod
    def _continuous_ge_age_ok(
        st: SymbolBState,
        *,
        side: BookSide,
        price: float,
        need_qty: int,
        at: datetime,
        age_need: float,
    ) -> bool:
        """True if qty ≥ need_qty continuously for ≥ age_need seconds ending at ``at``."""
        if need_qty <= 0:
            return False
        key = (side, float(price), int(need_qty))
        first = st.level_ge_qty_since.get(key)
        if first is None:
            return False
        return (at - first).total_seconds() >= age_need

    @staticmethod
    def _prune_recent_execs(
        st: SymbolBState, *, now: datetime, lookback: float
    ) -> None:
        cutoff = now - timedelta(seconds=max(lookback, 0.0) + 5.0)
        st.recent_execs = [e for e in st.recent_execs if e[0] >= cutoff]

    @staticmethod
    def _exec_at_price(
        st: SymbolBState,
        *,
        price: float,
        t_lo: datetime,
        t_hi: datetime,
    ) -> int:
        """Σ Exec at price p (either side) in [t_lo, t_hi] — FORMULAS §B8 echo."""
        total = 0
        px = float(price)
        for ts, p, q in st.recent_execs:
            if p == px and t_lo <= ts <= t_hi:
                total += int(q)
        return total

    def _echo_exec_map(
        self, st: SymbolBState, *, ts: datetime, params: BookParams
    ) -> dict[tuple[BookSide, float], int]:
        """Per (side, price) echo Σ for WallRegistry arming (price either-side)."""
        out: dict[tuple[BookSide, float], int] = {}
        if st.walls is None:
            return out
        look = float(params.echo_lookback_sec)
        for side, price, first in st.walls.tracked_levels():
            t_lo = first - timedelta(seconds=look)
            qty = self._exec_at_price(st, price=price, t_lo=t_lo, t_hi=ts)
            out[(side, float(price))] = qty
        return out

    def _echo_blocks_wall(
        self,
        st: SymbolBState,
        *,
        wall: WallState,
        t1: datetime,
        params: BookParams,
    ) -> bool:
        first = wall.first_seen or wall.t0
        t_lo = first - timedelta(seconds=float(params.echo_lookback_sec))
        exec_qty = self._exec_at_price(st, price=wall.price, t_lo=t_lo, t_hi=t1)
        if is_aggressor_echo(
            exec_at_level=exec_qty, wall_qty_t0=wall.qty0, params=params
        ):
            st.echo_suppressed_n += 1
            return True
        return False

    def on_quote_frame(
        self,
        *,
        symbol: str,
        quote: Any,
        ts: datetime,
        phase: str,
        exchange: str = "HOSE",
    ) -> None:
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
        bronze = parse_bronze_ref(getattr(quote, "bronze_ref", None))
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
            bronze_ref=bronze,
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
        bronze_ref: dict[str, Any] | None = None,
        bronze_refs: list[dict[str, Any]] | None = None,
        prev_last: float | None = None,
    ) -> None:
        """FORMULAS §B5–§B9 with §B8a one-snapshot look-ahead for STALE_BOOK."""
        ok, _flags = book_interval_valid(snap, phase=phase)
        if not ok:
            return
        pend = self._lookahead.get(symbol)
        incoming = _Lookahead(
            snap=snap,
            ts=ts,
            phase=phase,
            cum_vol=cum_vol,
            cum_val=cum_val,
            last=last,
            floor=floor,
            ceiling=ceiling,
            exchange=exchange,
            bronze_ref=bronze_ref,
            bronze_refs=bronze_refs,
            prev_last=prev_last,
        )
        if pend is None:
            self._lookahead[symbol] = incoming
            return
        st = self._state(symbol)
        p = self.params()
        # Look-ahead: if last_accepted A == incoming C and pend B differs within window → drop B
        if (
            st.last_snap is not None
            and st.last_ts is not None
            and is_stale_book_reversion(
                st.last_snap,
                pend.snap,
                incoming.snap,
                prev_ts=st.last_ts,
                next_ts=incoming.ts,
                max_sec=p.stale_book_max_sec,
            )
        ):
            st.stale_book_n += 1
            self._lookahead[symbol] = incoming
            return
        self._process_accepted(
            symbol,
            pend.snap,
            ts=pend.ts,
            phase=pend.phase,
            cum_vol=pend.cum_vol,
            cum_val=pend.cum_val,
            last=pend.last,
            floor=pend.floor,
            ceiling=pend.ceiling,
            exchange=pend.exchange,
            bronze_ref=pend.bronze_ref,
            bronze_refs=pend.bronze_refs,
            prev_last=pend.prev_last,
        )
        self._lookahead[symbol] = incoming

    def flush_lookahead(self) -> None:
        """Process buffered snaps (end of stream / before bars). No further STALE look-ahead."""
        for symbol, pend in list(self._lookahead.items()):
            self._process_accepted(
                symbol,
                pend.snap,
                ts=pend.ts,
                phase=pend.phase,
                cum_vol=pend.cum_vol,
                cum_val=pend.cum_val,
                last=pend.last,
                floor=pend.floor,
                ceiling=pend.ceiling,
                exchange=pend.exchange,
                bronze_ref=pend.bronze_ref,
                bronze_refs=pend.bronze_refs,
                prev_last=pend.prev_last,
            )
        self._lookahead.clear()

    def stale_book_counts(self) -> dict[str, int]:
        """Per-symbol STALE_BOOK counts (equities; report / DQ)."""
        return {
            sym: st.stale_book_n
            for sym, st in sorted(self._states.items())
            if st.stale_book_n > 0 and is_equity_symbol(sym)
        }

    def _emit_pull(
        self,
        *,
        symbol: str,
        st: SymbolBState,
        pull: PullEvent,
        ts: datetime,
        bronze_refs: list[dict[str, Any]],
    ) -> None:
        latch_key = (pull.side, float(pull.price), pull.t0)
        if latch_key in st.emitted_pull_keys:
            return
        lookback = int(self.params().qty_max_lookback_frames)
        mx = self._recent_max_qty(
            st, side=pull.side, price=float(pull.price), lookback=lookback
        )
        # Diagnostic only at emit — peak wall_qty_t0 may predate the lookback
        # window; clamp happens at arm / MULTI drop time.
        if mx is not None and (
            int(pull.qty) > mx or int(pull.cancel_sum) > mx
        ):
            st.qty_cap_violations_n += 1
        st.emitted_pull_keys.add(latch_key)
        eid = self._alloc_event()
        st.pulls.append((eid, pull))
        if pull.side is BookSide.BID:
            st.bar_acc.pull_count_bid += 1
        else:
            st.bar_acc.pull_count_ask += 1
        details: dict[str, Any] = {
            "dt": pull.dt_seconds,
            "qty_vnd": float(pull.cancel_sum) * float(pull.price),
            "distance_ticks_before": pull.dist_t0,
            "distance_ticks_after": pull.dist_t1,
            "t0": pull.t0.isoformat(),
            "t1": pull.t1.isoformat(),
            "net_cancel": pull.cancel_sum,
            "wall_qty_t0": pull.qty,
            "at_touch": bool(pull.at_touch),
            "bronze_refs": list(bronze_refs),
        }
        if pull.retreated_qty:
            details["retreated_qty"] = pull.retreated_qty
        if st.walls is not None and st.walls.level_size_warmup:
            details["warmup"] = [WARMUP_SAME_SESSION]
        self.events.append(
            {
                "event_id": eid,
                "ts": ts,
                "symbol": symbol,
                "kind": "PULL",
                "side": pull.side.value,
                "price": pull.price,
                "qty": pull.qty,
                "details": details,
                "session_date": self.session_date,
                "config_hash": self.config_hash,
                "run_id": self.run_id,
            }
        )

    def _emit_reprice(
        self,
        *,
        symbol: str,
        st: SymbolBState,
        ev: RepriceEvent,
        ts: datetime,
        bronze_refs: list[dict[str, Any]],
    ) -> None:
        latch_key = (ev.side, float(ev.price), ev.t0)
        if latch_key in st.emitted_reprice_keys or latch_key in st.emitted_pull_keys:
            return
        lookback = int(self.params().qty_max_lookback_frames)
        mx = self._recent_max_qty(
            st, side=ev.side, price=float(ev.price), lookback=lookback
        )
        if mx is not None and (
            int(ev.wall_qty_t0) > mx
            or int(ev.gross_drop) > mx
            or int(ev.moved_qty) > mx
        ):
            st.qty_cap_violations_n += 1
        st.emitted_reprice_keys.add(latch_key)
        # Latch also blocks a later PULL on the same wall (mutually exclusive)
        st.emitted_pull_keys.add(latch_key)
        eid = self._alloc_event()
        details: dict[str, Any] = {
            "dt": ev.dt_seconds,
            "t0": ev.t0.isoformat(),
            "t1": ev.t1.isoformat(),
            "new_price": ev.new_price,
            "moved_qty": ev.moved_qty,
            "cancelled_net": ev.cancelled_net,
            "wall_qty_t0": ev.wall_qty_t0,
            "net_cancel": ev.cancelled_net,
            "gross_drop": ev.gross_drop,
            "qty_vnd": float(ev.cancelled_net) * float(ev.price),
            "distance_ticks_before": ev.dist_t0,
            "distance_ticks_after": ev.dist_t1,
            "at_touch": bool(ev.at_touch),
            "bronze_refs": list(bronze_refs),
        }
        if st.walls is not None and st.walls.level_size_warmup:
            details["warmup"] = [WARMUP_SAME_SESSION]
        self.events.append(
            {
                "event_id": eid,
                "ts": ts,
                "symbol": symbol,
                "kind": "REPRICE",
                "side": ev.side.value,
                "price": ev.price,
                "qty": ev.wall_qty_t0,
                "details": details,
                "session_date": self.session_date,
                "config_hash": self.config_hash,
                "run_id": self.run_id,
            }
        )

    def _emit_multi_level_pull(
        self,
        *,
        symbol: str,
        st: SymbolBState,
        ev: MultiLevelPullEvent,
        bronze_refs: list[dict[str, Any]],
    ) -> None:
        # Latch by side + price set so the same cluster does not re-fire every snap
        key = (ev.side, tuple(sorted(px for px, _ in ev.levels)))
        if key in st.emitted_multi_keys:
            return
        st.emitted_multi_keys.add(key)
        eid = self._alloc_event()
        details: dict[str, Any] = {
            "levels": [
                {"price": px, "gross_drop": gd} for px, gd in ev.levels
            ],
            "total_qty": ev.total_qty,
            "total_vnd": ev.total_vnd,
            "net_cancel": ev.total_qty,
            "bronze_refs": list(bronze_refs),
        }
        self.events.append(
            {
                "event_id": eid,
                "ts": ev.t1,
                "symbol": symbol,
                "kind": "MULTI_LEVEL_PULL",
                "side": ev.side.value,
                "price": ev.levels[0][0] if ev.levels else None,
                "qty": ev.total_qty,
                "details": details,
                "session_date": self.session_date,
                "config_hash": self.config_hash,
                "run_id": self.run_id,
            }
        )

    def _process_accepted(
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
        bronze_ref: dict[str, Any] | None = None,
        bronze_refs: list[dict[str, Any]] | None = None,
        prev_last: float | None = None,
    ) -> None:
        """FORMULAS §B5–§B9 on one accepted (non-STALE_BOOK) snapshot."""
        ok, flags = book_interval_valid(snap, phase=phase)
        if not ok:
            return
        st = self._state(symbol)
        p = self.params()
        cfg = self.market_rules
        equity = is_equity_symbol(symbol)
        tick = float(
            tick_size(
                _tick_exchange(exchange),
                snap.bid[0].price if snap.bid else 0.0,
                config=cfg,
            )
        )

        st_ticks = spread_ticks(snap, tick_size=tick)
        dv = depth_vnd(snap)
        st.bar_acc.last_spread = st_ticks
        if dv is not None:
            st.bar_acc.last_depth_bid_vnd = dv[0]
            st.bar_acc.last_depth_ask_vnd = dv[1]
        st.bar_acc.last_obi = obi(snap)
        st.bar_acc.last_wobi = wobi(snap)

        prev = st.last_snap
        prev_bronze = st.last_bronze
        interval_refs: list[dict[str, Any]] = []
        if bronze_refs:
            interval_refs = list(bronze_refs)
        else:
            if prev_bronze:
                interval_refs.append(prev_bronze)
            if bronze_ref:
                interval_refs.append(bronze_ref)

        if prev is not None and st.last_ts is not None:
            st.bar_acc.ofi_sum += ofi_l1_l3(prev, snap)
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
            if st.virtual_book.observed is None:
                st.virtual_book.reset(prev)
            attr = st.virtual_book.on_interval(
                cur=snap,
                last_px=last if last is not None else (pl or 0.0),
                prev_last=pl if pl is not None else (last or 0.0),
                delta_vol=delta_vol,
                delta_val=delta_val,
                exchange=exchange,
                config=cfg,
            )
            # §B6 against previous accepted (= previous observed when book was stable)
            rem_bid = removed_depth_per_level(prev, snap, side=BookSide.BID)
            rem_ask = removed_depth_per_level(prev, snap, side=BookSide.ASK)
            # §B7: when book changed, Exec = Σ since previous observed book
            exec_bid_c = (
                attr.exec_bid_since_observed if attr.book_changed else attr.exec_bid
            )
            exec_ask_c = (
                attr.exec_ask_since_observed if attr.book_changed else attr.exec_ask
            )
            cancel_bid_m = cancellations_per_level(
                rem_bid, exec_bid_c, ambiguous=attr.ambiguous
            )
            cancel_ask_m = cancellations_per_level(
                rem_ask, exec_ask_c, ambiguous=attr.ambiguous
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

            if equity:
                assert st.walls is not None
                # Record recent execs (either side) for aggressor-echo guard
                for emap in (attr.exec_bid, attr.exec_ask):
                    for price, eqty in emap.items():
                        if eqty > 0:
                            st.recent_execs.append((ts, float(price), int(eqty)))
                self._prune_recent_execs(
                    st, now=ts, lookback=float(p.echo_lookback_sec)
                )
                # Accumulate Σ Exec at armed walls over (t0, t]
                for side, emap in (
                    (BookSide.BID, attr.exec_bid),
                    (BookSide.ASK, attr.exec_ask),
                ):
                    for price, eqty in emap.items():
                        if eqty <= 0:
                            continue
                        wall = st.walls.armed_wall(side, price)
                        if wall is None or ts <= wall.t0:
                            continue
                        key = (side, price)
                        st.exec_at_wall[key] = st.exec_at_wall.get(key, 0) + int(eqty)

                cw = confirm_window_sec(p)
                # Confirm pending REPRICE over distinct states in confirm window
                still_reprices: list[_PendingReprice] = []
                for pend_r in st.pending_reprices:
                    deadline = pend_r.confirm_deadline or (
                        pend_r.event.t1 + timedelta(seconds=cw)
                    )
                    pend_r.confirm_deadline = deadline
                    q_src_t1 = max(0, pend_r.wall.qty0 - pend_r.event.gross_drop)
                    q_src = level_qty_in_window(
                        snap, side=pend_r.event.side, price=pend_r.event.price
                    )
                    q_dest = level_qty_in_window(
                        snap, side=pend_r.event.side, price=pend_r.event.new_price
                    )
                    src_eff = 0 if q_src is None else int(q_src)
                    dest_eff = 0 if q_dest is None else int(q_dest)
                    src_changed = (
                        pend_r.last_src_qty is None or src_eff != pend_r.last_src_qty
                    )
                    dest_changed = (
                        pend_r.last_dest_qty is None or dest_eff != pend_r.last_dest_qty
                    )
                    if src_changed:
                        pend_r.last_src_qty = src_eff
                        if level_restored(q_t1=q_src_t1, q_now=src_eff):
                            pend_r.restored = True
                    if dest_changed:
                        pend_r.last_dest_qty = dest_eff
                        if not reprice_dest_confirmed(
                            qty_dest_next=dest_eff, moved_qty=pend_r.event.moved_qty
                        ):
                            # Dest fell below 0.8·moved on a distinct state → fail
                            pend_r.dest_ok = False
                    if pend_r.restored:
                        st.stale_book_n += 1
                        continue  # STALE_BOOK A→B→A — no emit
                    if ts < deadline:
                        still_reprices.append(pend_r)
                        continue
                    # Window elapsed: emit only if dest stayed confirmed
                    if pend_r.dest_ok and not self._echo_blocks_wall(
                        st, wall=pend_r.wall, t1=pend_r.event.t1, params=p
                    ):
                        self._emit_reprice(
                            symbol=symbol,
                            st=st,
                            ev=pend_r.event,
                            ts=pend_r.event.t1,
                            bronze_refs=pend_r.bronze_refs,
                        )
                st.pending_reprices = still_reprices

                still_pending: list[_PendingPull] = []
                for pend_p in st.pending_pulls:
                    deadline = pend_p.confirm_deadline or (
                        pend_p.t1 + timedelta(seconds=cw)
                    )
                    pend_p.confirm_deadline = deadline
                    q_next = level_qty_in_window(
                        snap, side=pend_p.wall.side, price=pend_p.wall.price
                    )
                    q_eff = 0 if q_next is None else int(q_next)
                    if pend_p.last_qty is None or q_eff != pend_p.last_qty:
                        pend_p.last_qty = q_eff
                        if level_restored(q_t1=pend_p.q_t1, q_now=q_eff):
                            pend_p.restored = True
                    if pend_p.restored:
                        st.stale_book_n += 1
                        continue  # STALE_BOOK — no PULL
                    if ts < deadline:
                        still_pending.append(pend_p)
                        continue
                    if not pull_confirmed(q_t1=pend_p.q_t1, q_next=q_eff):
                        continue
                    if self._echo_blocks_wall(
                        st, wall=pend_p.wall, t1=pend_p.t1, params=p
                    ):
                        continue
                    pull = PullEvent(
                        side=pend_p.wall.side,
                        price=pend_p.wall.price,
                        t0=pend_p.wall.t0,
                        t1=pend_p.t1,
                        qty=pend_p.wall.qty0,
                        qty_vnd=pend_p.wall.price * pend_p.wall.qty0,
                        dist_t0=pend_p.wall.dist_t0,
                        dist_t1=pend_p.dist_t1,
                        dt_seconds=(pend_p.t1 - pend_p.wall.t0).total_seconds(),
                        cancel_sum=pend_p.net_cancel_qty,
                        at_touch=pend_p.at_touch,
                        retreated_qty=pend_p.retreated_qty,
                    )
                    self._emit_pull(
                        symbol=symbol,
                        st=st,
                        pull=pull,
                        ts=pend_p.t1,
                        bronze_refs=pend_p.bronze_refs,
                    )
                st.pending_pulls = still_pending

                still_multis: list[_PendingMulti] = []
                for pend_m in st.pending_multis:
                    for px, q_t1 in pend_m.level_q_t1:
                        q_now = level_qty_in_window(
                            snap, side=pend_m.event.side, price=px
                        )
                        q_eff = 0 if q_now is None else int(q_now)
                        prev_q = pend_m.last_qty.get(px)
                        if prev_q is None or q_eff != prev_q:
                            pend_m.last_qty[px] = q_eff
                            if level_restored(q_t1=q_t1, q_now=q_eff):
                                pend_m.restored = True
                    if pend_m.restored:
                        st.stale_book_n += 1
                        continue
                    if ts < pend_m.confirm_deadline:
                        still_multis.append(pend_m)
                        continue
                    self._emit_multi_level_pull(
                        symbol=symbol,
                        st=st,
                        ev=pend_m.event,
                        bronze_refs=pend_m.bronze_refs,
                    )
                st.pending_multis = still_multis

                # Net-cancel candidates vs walls armed as of t−1 (before wall update)
                pending_keys = {(pp.wall.side, pp.wall.price) for pp in st.pending_pulls}
                pending_keys |= {
                    (pr.wall.side, pr.wall.price) for pr in st.pending_reprices
                }
                for wall in st.walls.armed_walls():
                    key = (wall.side, wall.price)
                    latch_key = (wall.side, float(wall.price), wall.t0)
                    if (
                        ts <= wall.t0
                        or key in pending_keys
                        or latch_key in st.emitted_pull_keys
                        or latch_key in st.emitted_reprice_keys
                    ):
                        continue
                    qty_now = level_qty_in_window(snap, side=wall.side, price=wall.price)
                    if qty_now is None:
                        continue
                    nc = net_cancel(
                        qty0=wall.qty0,
                        qty_t1=int(qty_now),
                        exec_sum=st.exec_at_wall.get(key, 0),
                    )
                    if nc > 0:
                        st.walls.note_cancel_touch(wall.side, wall.price)
                    if wall.side is BookSide.BID and snap.bid:
                        best = snap.bid[0].price
                        opp = snap.ask[0].price if snap.ask else None
                    elif wall.side is BookSide.ASK and snap.ask:
                        best = snap.ask[0].price
                        opp = snap.bid[0].price if snap.bid else None
                    else:
                        best = wall.price
                        opp = None
                    dist1 = ticks_between(
                        _tick_exchange(exchange), wall.price, best, config=cfg
                    )
                    at_touch = wall.dist_t0 == 0
                    # §B8.1 REPRICE before PULL (mutually exclusive under defaults)
                    rep = classify_reprice(
                        wall=wall,
                        t1=ts,
                        gross_drop=nc,
                        snap_t0=prev,
                        snap_t1=snap,
                        opposite_touch=opp,
                        params=p,
                        exchange=_tick_exchange(exchange),
                        config=cfg,
                        exec_map_t1=(
                            exec_ask_c if wall.side is BookSide.ASK else exec_bid_c
                        ),
                        at_touch=at_touch,
                    )
                    if rep is not None:
                        if self._echo_blocks_wall(st, wall=wall, t1=ts, params=p):
                            continue
                        st.pending_reprices.append(
                            _PendingReprice(
                                wall=wall,
                                event=rep,
                                bronze_refs=list(interval_refs),
                                confirm_deadline=ts + timedelta(seconds=cw),
                                dest_ok=True,
                            )
                        )
                        continue
                    retreated = retreated_qty_at(
                        side=wall.side, p=wall.price, snap_t0=prev, snap_t1=snap
                    )
                    cand = detect_pull(
                        wall=wall,
                        t1=ts,
                        net_cancel_qty=nc,
                        dist_t1=dist1,
                        params=p,
                        at_touch=at_touch,
                        retreated_qty=retreated,
                    )
                    if cand is not None:
                        if self._echo_blocks_wall(st, wall=wall, t1=ts, params=p):
                            continue
                        st.pending_pulls.append(
                            _PendingPull(
                                wall=wall,
                                t1=ts,
                                q_t1=int(qty_now),
                                dist_t1=dist1,
                                net_cancel_qty=nc,
                                bronze_refs=list(interval_refs),
                                at_touch=at_touch,
                                retreated_qty=retreated,
                                confirm_deadline=ts + timedelta(seconds=cw),
                                last_qty=int(qty_now),
                            )
                        )

                # §B8.4 MULTI_LEVEL_PULL — experimental; gated by multi_pull_enabled.
                cutoff = ts - timedelta(seconds=p.multi_pull_max_sec)
                lookback_n = int(p.qty_max_lookback_frames)
                for qk, until in list(st.level_shift_quarantine.items()):
                    if until <= ts:
                        st.level_shift_quarantine.pop(qk, None)
                if p.multi_pull_enabled:
                    thr_raw = st.walls.wall_qty_threshold()
                    wall_thr = float(thr_raw) if thr_raw is not None else None
                    for side, rem_map, exec_map in (
                        (BookSide.BID, rem_bid, exec_bid_c),
                        (BookSide.ASK, rem_ask, exec_ask_c),
                    ):
                        levels_prev = (
                            list(prev.bid[:3])
                            if side is BookSide.BID
                            else list(prev.ask[:3])
                        )
                        if side is BookSide.BID and prev.bid:
                            best_prev = prev.bid[0].price
                        elif side is BookSide.ASK and prev.ask:
                            best_prev = prev.ask[0].price
                        else:
                            best_prev = None
                        for lv in levels_prev:
                            px = float(lv.price)
                            if st.level_shift_quarantine.get((side, px), ts) > ts:
                                continue
                            q0 = self._cap_qty(
                                st,
                                side=side,
                                price=px,
                                qty=int(lv.qty),
                                lookback=lookback_n,
                            )
                            rem = int(rem_map.get(px, 0))
                            ex = int(exec_map.get(px, 0))
                            gd = max(0, rem - ex)
                            if gd <= 0 or q0 <= 0:
                                continue
                            mx = self._recent_max_qty(
                                st, side=side, price=px, lookback=lookback_n
                            )
                            if mx is not None and gd > mx:
                                st.qty_cap_violations_n += 1
                                continue
                            armed = st.walls.armed_wall(side, px) is not None
                            # Age at drop time (before this snap clears ge-clocks).
                            age_ok = False
                            if wall_thr is not None and wall_thr > 0:
                                need = max(int(wall_thr), int(0.8 * float(q0)))
                                best = best_prev if best_prev is not None else px
                                dist0 = ticks_between(
                                    _tick_exchange(exchange),
                                    px,
                                    best,
                                    config=cfg,
                                )
                                age_need = (
                                    p.l1_min_age_sec
                                    if dist0 == 0
                                    else p.wall_min_age_sec
                                )
                                age_ok = self._continuous_ge_age_ok(
                                    st,
                                    side=side,
                                    price=px,
                                    need_qty=need,
                                    at=ts,
                                    age_need=age_need,
                                )
                            st.recent_level_drops.append(
                                _LevelDropObs(
                                    ts=ts,
                                    side=side,
                                    price=px,
                                    q0=q0,
                                    gross_drop=gd,
                                    armed=armed,
                                    age_ok=age_ok,
                                )
                            )
                    st.recent_level_drops = [
                        o for o in st.recent_level_drops if o.ts >= cutoff
                    ]
                    pending_multi_sides = {pm.event.side for pm in st.pending_multis}
                    for side in (BookSide.BID, BookSide.ASK):
                        if side in pending_multi_sides:
                            continue
                        if wall_thr is None or wall_thr <= 0:
                            continue
                        acc: dict[float, list[Any]] = {}
                        for o in sorted(
                            (x for x in st.recent_level_drops if x.side is side),
                            key=lambda x: x.ts,
                        ):
                            if st.level_shift_quarantine.get((side, o.price), ts) > ts:
                                continue
                            cur = acc.get(o.price)
                            if cur is None:
                                # [q0, drop_ts, armed, age_ok]
                                acc[o.price] = [o.q0, o.ts, o.armed, o.age_ok]
                            else:
                                cur[2] = bool(cur[2] or o.armed)
                                cur[3] = bool(cur[3] or o.age_ok)
                        qty_t1: dict[float, int] = {}
                        for px in acc:
                            qn = level_qty_in_window(snap, side=side, price=px)
                            qty_t1[float(px)] = 0 if qn is None else int(qn)
                        drop_ts = [v[1] for v in acc.values()]
                        qty_cluster_t0: dict[float, int] = {}
                        t_anchor = min(drop_ts) if drop_ts else ts
                        if drop_ts:
                            hist = [
                                (hts, m)
                                for hts, hside, m in st.top3_qty_hist
                                if hside is side and hts < t_anchor
                            ]
                            if hist:
                                _hts, m0 = hist[-1]
                                for px in acc:
                                    qty_cluster_t0[float(px)] = int(
                                        m0.get(float(px), 0)
                                    )
                        multi = detect_multi_level_pull(
                            side=side,
                            t1=ts,
                            level_drops=[
                                (
                                    px,
                                    int(v[0]),
                                    max(0, int(v[0]) - qty_t1.get(float(px), 0)),
                                    bool(v[2]),
                                    bool(v[3]),
                                )
                                for px, v in acc.items()
                            ],
                            wall_qty_threshold=float(wall_thr),
                            params=p,
                            qty_t1_by_price=qty_t1,
                            qty_cluster_t0_by_price=qty_cluster_t0 or None,
                        )
                        if multi == "LEVEL_SHIFT_SUPPRESSED":
                            st.level_shift_suppressed_n += 1
                            q_until = ts + timedelta(
                                seconds=float(p.stale_book_max_sec)
                            )
                            for px in acc:
                                st.level_shift_quarantine[(side, float(px))] = q_until
                            continue
                        if isinstance(multi, MultiLevelPullEvent):
                            # Cap check on emitted levels
                            bad = False
                            for px, gd in multi.levels:
                                mx = self._recent_max_qty(
                                    st,
                                    side=side,
                                    price=float(px),
                                    lookback=lookback_n,
                                )
                                if mx is not None and int(gd) > mx:
                                    st.qty_cap_violations_n += 1
                                    bad = True
                                    break
                            if bad:
                                continue
                            mkey = (
                                multi.side,
                                tuple(sorted(px for px, _ in multi.levels)),
                            )
                            if mkey in st.emitted_multi_keys:
                                continue
                            level_q_t1 = [
                                (float(px), qty_t1.get(float(px), 0))
                                for px, _gd in multi.levels
                            ]
                            st.pending_multis.append(
                                _PendingMulti(
                                    event=multi,
                                    level_q_t1=level_q_t1,
                                    bronze_refs=list(interval_refs),
                                    confirm_deadline=ts + timedelta(seconds=cw),
                                    last_qty={px: q for px, q in level_q_t1},
                                )
                            )

                # Track top-3 qty hist + continuous ge-qty presence + recent max.
                hist_cutoff = ts - timedelta(
                    seconds=max(p.multi_pull_max_sec, 2.0) + 1.0
                )
                thr_for_age = st.walls.wall_qty_threshold() if st.walls else None
                seen_ge: set[tuple[BookSide, float, int]] = set()
                for side, levels in (
                    (BookSide.BID, snap.bid[:3]),
                    (BookSide.ASK, snap.ask[:3]),
                ):
                    qty_map = {float(lv.price): int(lv.qty) for lv in levels}
                    st.top3_qty_hist.append((ts, side, qty_map))
                    for lv in levels:
                        px = float(lv.price)
                        q = int(lv.qty)
                        st.recent_top3_qty.append((ts, side, px, q))
                        # Maintain continuous-presence clocks for common needs.
                        needs = {1, q}
                        if thr_for_age is not None:
                            needs.add(int(thr_for_age))
                            needs.add(max(int(thr_for_age), int(0.8 * q)))
                        # Keep prior need clocks while qty still meets them
                        # (small drops must not reset age — FORMULAS §B8.4).
                        for gkey in list(st.level_ge_qty_since):
                            if (
                                gkey[0] is side
                                and float(gkey[1]) == px
                                and q >= int(gkey[2])
                            ):
                                needs.add(int(gkey[2]))
                        for need in needs:
                            if need <= 0:
                                continue
                            gkey = (side, px, int(need))
                            if q >= need:
                                seen_ge.add(gkey)
                                if gkey not in st.level_ge_qty_since:
                                    st.level_ge_qty_since[gkey] = ts
                            else:
                                st.level_ge_qty_since.pop(gkey, None)
                # Drop ge-keys for prices no longer meeting need / left top-3.
                for gkey in list(st.level_ge_qty_since):
                    if gkey not in seen_ge:
                        st.level_ge_qty_since.pop(gkey, None)
                st.top3_qty_hist = [
                    h for h in st.top3_qty_hist if h[0] >= hist_cutoff
                ]
                # Bound recent_top3_qty memory (~lookback frames × 6 levels).
                max_keep = max(lookback_n, 32) * 6
                if len(st.recent_top3_qty) > max_keep:
                    st.recent_top3_qty = st.recent_top3_qty[-max_keep:]

                echo_map = self._echo_exec_map(st, ts=ts, params=p)
                wall_upd = st.walls.on_snapshot(
                    snap,
                    ts=ts,
                    exchange=exchange,
                    floor=floor,
                    ceiling=ceiling,
                    config=cfg,
                    exec_since_first=echo_map,
                )
                for key in wall_upd.newly_armed:
                    st.exec_at_wall[key] = 0
                for key in wall_upd.dropped:
                    # Keep pending_pulls: disappearance at t1 is what §B8 confirms next
                    st.exec_at_wall.pop(key, None)

                for side, emap in (
                    (BookSide.BID, exec_bid_c),
                    (BookSide.ASK, exec_ask_c),
                ):
                    if is_sweep(
                        prev,
                        snap,
                        exec_map=emap,
                        side=side,
                        ambiguous=attr.ambiguous,
                    ):
                        pref = sweep_pre_ref(prev, side=side, tick_size=tick)
                        if pref is None:
                            continue
                        s_pre, q_pre, l1_px = pref
                        st.open_sweeps.append(
                            _OpenSweep(
                                side=side,
                                t0=ts,
                                s_pre=s_pre,
                                q_pre=q_pre,
                                price=l1_px,
                                tick=tick,
                                bronze_refs=list(interval_refs),
                            )
                        )

        # Update open sweeps (equities only) — recovery on u > t0
        if equity and st.open_sweeps:
            still_open: list[_OpenSweep] = []
            for sw in st.open_sweeps:
                if sw.closed_at is not None:
                    continue
                if ts <= sw.t0:
                    still_open.append(sw)
                    continue
                elapsed = (ts - sw.t0).total_seconds()
                # Cap first: never let recovery across lunch produce τ_lb > 120 s
                if elapsed >= p.resilience_censor_sec:
                    sw.censor = CENSORED_CAP
                    sw.closed_at = ts
                else:
                    recovered = sweep_recovered(
                        snap,
                        side=sw.side,
                        s_pre=sw.s_pre,
                        q_pre=sw.q_pre,
                        tick_size=sw.tick,
                        params=p,
                    )
                    if recovered:
                        sw.recovered = True
                        sw.tau_rec = elapsed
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
                            "price": sw.price,
                            "qty": sw.q_pre,
                            "details": {
                                "t0": sw.t0.isoformat(),
                                "t1": sw.closed_at.isoformat(),
                                "s_pre": sw.s_pre,
                                "q_pre": sw.q_pre,
                                "tau_rec": sw.tau_rec,
                                "tau_lb": sw.tau_lb_val,
                                "tau_censor": sw.censor,
                                "bronze_refs": list(sw.bronze_refs),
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

        if equity and st.walls is not None and prev is None:
            echo_map0 = self._echo_exec_map(st, ts=ts, params=p)
            wall_upd = st.walls.on_snapshot(
                snap,
                ts=ts,
                exchange=exchange,
                floor=floor,
                ceiling=ceiling,
                config=cfg,
                exec_since_first=echo_map0,
            )
            for key in wall_upd.newly_armed:
                st.exec_at_wall[key] = 0
            for key in wall_upd.dropped:
                st.exec_at_wall.pop(key, None)

        if equity and st.walls is not None and st.walls.level_size_warmup:
            seed = sum(ord(c) for c in symbol)
            st.walls.ingest_level_sizes(snap_level_qtys(snap), rng_seed=seed)

        if st.virtual_book.observed is None:
            st.virtual_book.reset(snap)

        st.last_snap = snap
        st.last_ts = ts
        st.last_px = last
        st.last_bronze = bronze_ref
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
        """1-minute persist: spread/depth/OBI/OFI for all; equity CR/zCR/thin/τ/pulls."""
        st = self._state(symbol)
        p = self.params()
        equity = is_equity_symbol(symbol)
        bl = dict(self.analytics.get("baseline") or {})
        rob = dict(self.analytics.get("robust") or {})
        n_min = int(bl.get("min_points", 30))
        mad_scale = float(rob.get("mad_scale", 1.4826))
        iqr_scale = float(rob.get("iqr_scale", 1.349))

        # Always: last-in-bar book surface metrics
        self._metric(
            ts=bar_ts, symbol=symbol, name=B_SPREAD_TICKS, value=st.bar_acc.last_spread
        )
        self._metric(
            ts=bar_ts,
            symbol=symbol,
            name=B_DEPTH_BID_VND,
            value=st.bar_acc.last_depth_bid_vnd,
        )
        self._metric(
            ts=bar_ts,
            symbol=symbol,
            name=B_DEPTH_ASK_VND,
            value=st.bar_acc.last_depth_ask_vnd,
        )
        self._metric(ts=bar_ts, symbol=symbol, name=B_OBI, value=st.bar_acc.last_obi)
        self._metric(ts=bar_ts, symbol=symbol, name=B_WOBI, value=st.bar_acc.last_wobi)
        self._metric(
            ts=bar_ts, symbol=symbol, name=B_OFI, value=float(st.bar_acc.ofi_sum)
        )

        if not equity:
            st.bar_acc = _BarAcc()
            return

        cb, ca = st.bar_acc.cancel_bid, st.bar_acc.cancel_ask
        db, da = st.bar_acc.depth_bid_prev, st.bar_acc.depth_ask_prev
        if bar is not None and cb == 0 and ca == 0:
            cb = int(bar.cancel_bid or 0)
            ca = int(bar.cancel_ask or 0)
            if db == 0 and da == 0 and st.last_snap is not None:
                d = depth_shares(st.last_snap)
                if d is not None:
                    db, da = d

        cr_b = cancel_ratio(cancel_sum=cb, depth_prev_sum=db)
        cr_a = cancel_ratio(cancel_sum=ca, depth_prev_sum=da)
        self._metric(ts=bar_ts, symbol=symbol, name=B_CR_BID, value=cr_b)
        self._metric(ts=bar_ts, symbol=symbol, name=B_CR_ASK, value=cr_a)
        self._metric(
            ts=bar_ts,
            symbol=symbol,
            name=B_PULL_COUNT_BID,
            value=float(st.bar_acc.pull_count_bid),
        )
        self._metric(
            ts=bar_ts,
            symbol=symbol,
            name=B_PULL_COUNT_ASK,
            value=float(st.bar_acc.pull_count_ask),
        )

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

        depth_total = None
        spread = st.bar_acc.last_spread
        if (
            st.bar_acc.last_depth_bid_vnd is not None
            and st.bar_acc.last_depth_ask_vnd is not None
        ):
            depth_total = (
                st.bar_acc.last_depth_bid_vnd + st.bar_acc.last_depth_ask_vnd
            )
        thin = False
        if depth_total is not None and spread is not None:
            depth_bl = list(self.depth_baseline)
            if len(depth_bl) < n_min:
                if "WARMUP_SAME_SESSION" not in warmup:
                    warmup.append("WARMUP_SAME_SESSION")
                depth_bl = depth_bl + [depth_total]
            thin = thin_book(
                depth_vnd_total=depth_total,
                depth_baseline=depth_bl,
                spread_ticks=spread,
                params=p,
            )
        st.last_thin_bid = thin
        st.last_thin_ask = thin
        self._metric(
            ts=bar_ts,
            symbol=symbol,
            name=B_THIN_BOOK,
            value=1.0 if thin else 0.0,
            details={"warmup": list(warmup)},
        )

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
            for sw in st.open_sweeps:
                if sw.closed_at is None:
                    elapsed = (bar_ts - sw.t0).total_seconds()
                    # Pathological: open past the 120 s cap → CENSORED_CAP; else phase end
                    if elapsed >= p.resilience_censor_sec:
                        sw.censor = CENSORED_CAP
                    else:
                        sw.censor = CENSORED_PHASE
                    sw.closed_at = bar_ts
                    sw.tau_lb_val = tau_lb(
                        recovered=False,
                        tau_rec=None,
                        elapsed_sec=elapsed,
                        censor=sw.censor,
                        params=p,
                    )
                    eid = self._alloc_event()
                    self.events.append(
                        {
                            "event_id": eid,
                            "ts": sw.closed_at,
                            "symbol": symbol,
                            "kind": "SWEEP",
                            "side": sw.side.value,
                            "price": sw.price,
                            "qty": sw.q_pre,
                            "details": {
                                "t0": sw.t0.isoformat(),
                                "t1": sw.closed_at.isoformat(),
                                "s_pre": sw.s_pre,
                                "q_pre": sw.q_pre,
                                "tau_rec": None,
                                "tau_lb": sw.tau_lb_val,
                                "tau_censor": sw.censor,
                                "bronze_refs": list(sw.bronze_refs),
                            },
                            "session_date": self.session_date,
                            "config_hash": self.config_hash,
                            "run_id": self.run_id,
                        }
                    )
            st.open_sweeps = []
            if st.traps is not None:
                st.traps.end_phase(ts=bar_ts)
                self._flush_traps(symbol, st)
            st.bar_acc = _BarAcc()
            return

        if DEGENERATE_BASELINE not in warmup:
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
                sev: Severity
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
        self.alerts = [r for r in self.alerts if r.get("symbol") != symbol] + rows

    def process_bars(self, bars: Sequence[BarRow]) -> None:
        self.flush_lookahead()
        for bar in bars:
            if bar.bar_sec != 60:
                continue
            self.on_bar(bar.symbol, bar.bar_end, bar=bar)

    def end_session_phase(self, *, ts: datetime) -> None:
        self.flush_lookahead()
        for sym, _st in self._states.items():
            self.on_bar(sym, ts, ended_by_phase=True)
