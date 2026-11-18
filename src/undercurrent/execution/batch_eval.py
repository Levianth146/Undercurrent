"""FORMULAS §S4 — research batch_eval accuracy tables (CLI entry)."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import sys
from dataclasses import asdict, dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal
from zoneinfo import ZoneInfo

from undercurrent.analytics.book import BookLevel as ABookLevel
from undercurrent.analytics.book import BookSnapshot as ABookSnapshot
from undercurrent.execution.impact import BookLevel as IBookLevel
from undercurrent.execution.impact import build_ev_profile
from undercurrent.execution.pretrade import (
    BookSnapshot as PBookSnapshot,
)
from undercurrent.execution.pretrade import (
    IntegrityContext,
    load_fees,
    load_limits,
    pretrade,
)
from undercurrent.execution.simulator import (
    IntervalContext,
    PullWindow,
    SimOrderState,
    advance_order_on_interval,
    delta_v_market,
    end_session,
    finalize_phantom_split,
    pull_windows_from_events,
)
from undercurrent.execution.tca import OPEN_LOOP_BIAS_NOTE, build_tca, tca_to_dict
from undercurrent.market_rules import is_continuous_phase, session_phase_at

HCM = ZoneInfo("Asia/Ho_Chi_Minh")
GateOverall = Literal["PASS", "WARN", "REJECT"]

PARTICIPATION_BUCKETS: tuple[tuple[str, float, float | None], ...] = (
    ("[0,1%)", 0.0, 0.01),
    ("[1,5%)", 0.01, 0.05),
    ("[5,10%)", 0.05, 0.10),
    ("[10,25%)", 0.10, 0.25),
    ("[25%,∞)", 0.25, None),
)

NOTIONAL_BUCKETS_BN: tuple[tuple[str, float, float | None], ...] = (
    ("[0.5,2)", 0.5, 2.0),
    ("[2,5)", 2.0, 5.0),
    ("[5,10)", 5.0, 10.0),
    ("[10,20]", 10.0, 20.0),
)

_CONT_WINDOWS: tuple[tuple[time, time], ...] = (
    (time(9, 15), time(11, 30)),
    (time(13, 0), time(14, 30)),
)


@dataclass(frozen=True, slots=True)
class AccuracyRow:
    bucket: str
    gate_overall: str
    n: int
    mae: float | None
    bias: float | None
    coverage: float | None
    insufficient: bool
    mean_refused_at_pull_share_pct: float | None = None
    p90_refused_at_pull_share_pct: float | None = None
    mean_refused_cancel_share_pct: float | None = None
    p90_refused_cancel_share_pct: float | None = None


@dataclass
class SampleOrder:
    notional_vnd: float
    participation: float
    gate_overall: GateOverall
    is_bps: float
    i_lo: float
    i_hi: float
    # extras for per-order JSON
    symbol: str = ""
    side: str = "BUY"
    session_date: str = ""
    decision_ts: str = ""
    minutes: int | None = None
    status: str = "PARTIAL_EOD"
    filled_qty: int = 0
    phantom_refused_qty: int = 0
    refused_at_pull_qty: int = 0
    refused_cancel_qty: int = 0
    refused_at_pull_vnd: str = "0"
    refused_cancel_vnd: str = "0"
    # FORMULAS §S4 — share % = qty / (filled + total refused) · 100
    refused_at_pull_share_pct: float = 0.0
    refused_cancel_share_pct: float = 0.0
    tca_hash: str = ""
    forecast_result_hash: str | None = None


@dataclass
class _Draw:
    draw_id: int
    session_date: str
    decision_ts: datetime
    symbol: str
    side: Literal["BUY", "SELL"]
    notional_vnd: float
    attached: bool = False
    order: SimOrderState | None = None
    gate_overall: GateOverall = "PASS"
    i_lo: float = 0.0
    i_hi: float = 0.0
    minutes: int | None = None
    participation: float = 0.0
    p_dec: Decimal = Decimal(0)
    p_arr: Decimal = Decimal(0)
    forecast_hash: str | None = None
    mid_end: Decimal = Decimal(0)


@dataclass
class _PrevFrame:
    ts: datetime
    cum_vol: int
    snap: ABookSnapshot
    phase: str


def log_uniform_notional(rng: random.Random, *, lo: float = 5e8, hi: float = 2e10) -> float:
    """Log-uniform on [lo, hi] VND."""
    return math.exp(rng.uniform(math.log(lo), math.log(hi)))


def sample_cont_ts(rng: random.Random, session_date: date) -> datetime:
    """Uniform random timestamp inside HOSE CONT_AM or CONT_PM."""
    durations = []
    for a, b in _CONT_WINDOWS:
        da = datetime.combine(session_date, a)
        db = datetime.combine(session_date, b)
        durations.append(((db - da).total_seconds(), a, b))
    total = sum(d[0] for d in durations)
    pick = rng.uniform(0, total)
    acc = 0.0
    for secs, a, _b in durations:
        if pick <= acc + secs:
            offset = pick - acc
            return datetime.combine(session_date, a, tzinfo=HCM) + timedelta(
                seconds=offset
            )
        acc += secs
    a, _b2 = _CONT_WINDOWS[-1]
    return datetime.combine(session_date, a, tzinfo=HCM)


def participation_bucket(part: float) -> str:
    for name, a, b in PARTICIPATION_BUCKETS:
        if b is None:
            if part >= a:
                return name
        elif a <= part < b:
            return name
    return PARTICIPATION_BUCKETS[-1][0]


def notional_bucket_bn(notional_vnd: float) -> str:
    bn = notional_vnd / 1e9
    for name, a, b in NOTIONAL_BUCKETS_BN:
        if b is None:
            if bn >= a:
                return name
        elif name.endswith("]"):
            if a <= bn <= b:
                return name
        elif a <= bn < b:
            return name
    return NOTIONAL_BUCKETS_BN[-1][0]


def _percentile(xs: list[float], p: float) -> float | None:
    """Linear-interpolation percentile; ``p`` in [0, 1]."""
    if not xs:
        return None
    ys = sorted(xs)
    if len(ys) == 1:
        return ys[0]
    k = (len(ys) - 1) * p
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return ys[int(k)]
    return ys[f] * (c - k) + ys[c] * (k - f)


def refused_share_pct(
    *,
    refused_qty: int,
    filled_qty: int,
    refused_at_pull_qty: int,
    refused_cancel_qty: int,
) -> float:
    """FORMULAS §S4 — refused_qty / (filled + total refused) as percent."""
    denom = int(filled_qty) + int(refused_at_pull_qty) + int(refused_cancel_qty)
    if denom <= 0:
        return 0.0
    return 100.0 * float(refused_qty) / float(denom)


def _cell_stats(
    rows: list[SampleOrder],
) -> tuple[
    int,
    float | None,
    float | None,
    float | None,
    bool,
    float | None,
    float | None,
    float | None,
    float | None,
]:
    n = len(rows)
    if n == 0:
        return 0, None, None, None, True, None, None, None, None
    errs = [r.is_bps - 0.5 * (r.i_lo + r.i_hi) for r in rows]
    mae = sum(abs(e) for e in errs) / n
    bias = sum(errs) / n
    cov = sum(1 for r in rows if r.i_lo <= r.is_bps <= r.i_hi) / n
    pulls = [r.refused_at_pull_share_pct for r in rows]
    cancels = [r.refused_cancel_share_pct for r in rows]
    return (
        n,
        mae,
        bias,
        cov,
        n < 20,
        sum(pulls) / n,
        _percentile(pulls, 0.90),
        sum(cancels) / n,
        _percentile(cancels, 0.90),
    )


def accuracy_table(
    samples: list[SampleOrder],
    *,
    by: Literal["participation", "notional"],
) -> list[AccuracyRow]:
    out: list[AccuracyRow] = []
    bucket_fn = participation_bucket if by == "participation" else notional_bucket_bn
    bucket_names = (
        [b[0] for b in PARTICIPATION_BUCKETS]
        if by == "participation"
        else [b[0] for b in NOTIONAL_BUCKETS_BN]
    )
    for bname in bucket_names:
        for gate in ("ALL", "PASS", "WARN", "REJECT"):
            subset = [
                s
                for s in samples
                if bucket_fn(s.participation if by == "participation" else s.notional_vnd)
                == bname
                and (gate == "ALL" or s.gate_overall == gate)
            ]
            (
                n,
                mae,
                bias,
                cov,
                insuff,
                mean_pull,
                p90_pull,
                mean_cancel,
                p90_cancel,
            ) = _cell_stats(subset)
            out.append(
                AccuracyRow(
                    bucket=bname,
                    gate_overall=gate,
                    n=n,
                    mae=mae,
                    bias=bias,
                    coverage=cov,
                    insufficient=insuff,
                    mean_refused_at_pull_share_pct=mean_pull,
                    p90_refused_at_pull_share_pct=p90_pull,
                    mean_refused_cancel_share_pct=mean_cancel,
                    p90_refused_cancel_share_pct=p90_cancel,
                )
            )
    return out


def table_hash(rows: list[AccuracyRow]) -> str:
    payload = [
        {
            "bucket": r.bucket,
            "gate": r.gate_overall,
            "n": r.n,
            "mae": r.mae,
            "bias": r.bias,
            "coverage": r.coverage,
            "insufficient": r.insufficient,
            "mean_refused_at_pull_share_pct": r.mean_refused_at_pull_share_pct,
            "p90_refused_at_pull_share_pct": r.p90_refused_at_pull_share_pct,
            "mean_refused_cancel_share_pct": r.mean_refused_cancel_share_pct,
            "p90_refused_cancel_share_pct": r.p90_refused_cancel_share_pct,
        }
        for r in rows
    ]
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def render_report(
    *,
    dates: list[str],
    primary: list[AccuracyRow],
    secondary: list[AccuracyRow],
    seed: int,
    n: int,
) -> str:
    preliminary = len(dates) < 5
    lines = [
        "# Batch TCA accuracy (FORMULAS §S4)",
        "",
        "Công cụ phân tích học thuật, không phải khuyến nghị đầu tư.",
        "",
        f"dates={','.join(dates)} n={n} seed={seed}",
        f"PRELIMINARY={preliminary}",
        "",
        f"**Open-loop bias:** {OPEN_LOOP_BIAS_NOTE}",
        "",
        "## Primary (participation Q·P_ref/ADV20_vnd)",
        "",
    ]
    for r in primary:
        if r.gate_overall != "ALL":
            continue
        lines.append(
            f"- {r.bucket}: n={r.n} mae={r.mae} bias={r.bias} "
            f"coverage={r.coverage} insufficient={r.insufficient} "
            f"mean_refused_at_pull_share_pct={r.mean_refused_at_pull_share_pct} "
            f"p90_refused_at_pull_share_pct={r.p90_refused_at_pull_share_pct} "
            f"mean_refused_cancel_share_pct={r.mean_refused_cancel_share_pct} "
            f"p90_refused_cancel_share_pct={r.p90_refused_cancel_share_pct}"
        )
    lines += ["", "## Secondary (notional bn)", ""]
    for r in secondary:
        if r.gate_overall != "ALL":
            continue
        lines.append(
            f"- {r.bucket}: n={r.n} mae={r.mae} bias={r.bias} "
            f"coverage={r.coverage} insufficient={r.insufficient} "
            f"mean_refused_at_pull_share_pct={r.mean_refused_at_pull_share_pct} "
            f"p90_refused_at_pull_share_pct={r.p90_refused_at_pull_share_pct} "
            f"mean_refused_cancel_share_pct={r.mean_refused_cancel_share_pct} "
            f"p90_refused_cancel_share_pct={r.p90_refused_cancel_share_pct}"
        )
    return "\n".join(lines) + "\n"


def _report_stem(dates: list[str], seed: int) -> str:
    return f"batch_accuracy-{'_'.join(dates)}-seed{seed}"


def _analytics_book(q: Any) -> ABookSnapshot | None:
    bids: list[ABookLevel] = []
    asks: list[ABookLevel] = []
    for i in range(1, 4):
        bp = getattr(q, f"bid_px_{i}", None)
        bq = getattr(q, f"bid_qty_{i}", None)
        ap = getattr(q, f"ask_px_{i}", None)
        aq = getattr(q, f"ask_qty_{i}", None)
        if bp is not None and bq is not None:
            bids.append(ABookLevel(float(bp), int(bq)))
        if ap is not None and aq is not None:
            asks.append(ABookLevel(float(ap), int(aq)))
    if not bids and not asks:
        return None
    return ABookSnapshot(bid=bids, ask=asks)


def _pretrade_book(q: Any, *, phase: str) -> PBookSnapshot | None:
    def lvl(px: Any, qty: Any) -> IBookLevel | None:
        if px is None or qty is None:
            return None
        return IBookLevel(px=Decimal(str(px)), qty=int(qty))

    bids = tuple(
        x
        for x in (
            lvl(getattr(q, "bid_px_1", None), getattr(q, "bid_qty_1", None)),
            lvl(getattr(q, "bid_px_2", None), getattr(q, "bid_qty_2", None)),
            lvl(getattr(q, "bid_px_3", None), getattr(q, "bid_qty_3", None)),
        )
        if x is not None
    )
    asks = tuple(
        x
        for x in (
            lvl(getattr(q, "ask_px_1", None), getattr(q, "ask_qty_1", None)),
            lvl(getattr(q, "ask_px_2", None), getattr(q, "ask_qty_2", None)),
            lvl(getattr(q, "ask_px_3", None), getattr(q, "ask_qty_3", None)),
        )
        if x is not None
    )
    if not bids and not asks:
        return None
    ts = getattr(q, "recv_ts", None) or getattr(q, "exchange_ts", None)
    if not isinstance(ts, datetime):
        return None
    ceil = getattr(q, "ceil_px", None)
    floor = getattr(q, "floor_px", None)
    return PBookSnapshot(
        exchange_ts=getattr(q, "exchange_ts", None) or ts,
        recv_ts=ts,
        phase=phase,
        bids=bids,
        asks=asks,
        ceil_px=Decimal(str(ceil)) if ceil is not None else None,
        floor_px=Decimal(str(floor)) if floor is not None else None,
        bronze_ref=getattr(q, "bronze_ref", None),
        last_recv_ts=ts,
    )


def _mid_from_snap(snap: ABookSnapshot) -> Decimal:
    if snap.bid and snap.ask:
        return (Decimal(str(snap.bid[0].price)) + Decimal(str(snap.ask[0].price))) / 2
    if snap.ask:
        return Decimal(str(snap.ask[0].price))
    if snap.bid:
        return Decimal(str(snap.bid[0].price))
    return Decimal(1)


def sample_draws(
    rng: random.Random,
    *,
    dates: list[str],
    n: int,
    universe_by_date: dict[str, list[str]],
) -> list[_Draw]:
    draws: list[_Draw] = []
    for i in range(n):
        d_s = dates[rng.randrange(len(dates))]
        syms = universe_by_date.get(d_s) or []
        if not syms:
            continue
        sym = syms[rng.randrange(len(syms))]
        side: Literal["BUY", "SELL"] = "BUY" if rng.random() < 0.5 else "SELL"
        notion = log_uniform_notional(rng)
        ts = sample_cont_ts(rng, date.fromisoformat(d_s))
        draws.append(
            _Draw(
                draw_id=i + 1,
                session_date=d_s,
                decision_ts=ts,
                symbol=sym,
                side=side,
                notional_vnd=notion,
            )
        )
    return draws


def _attach_draw(
    draw: _Draw,
    *,
    quote: Any,
    phase: str,
    limits: Any,
    fees: Any,
    adv: Decimal | None,
    sig: float | None,
    rho: float,
) -> None:
    pbook = _pretrade_book(quote, phase=phase)
    as_of = getattr(quote, "recv_ts", None) or draw.decision_ts
    adv_shares = 0.0
    if adv and pbook:
        px = (
            pbook.asks[0].px
            if draw.side == "BUY" and pbook.asks
            else (pbook.bids[0].px if pbook.bids else Decimal(0))
        )
        if px > 0:
            adv_shares = float(adv / px)
    ev = build_ev_profile(
        prior_session_slot_vols={}, n_prior_sessions=0, adv20_shares=adv_shares
    )
    result = pretrade(
        symbol=draw.symbol,
        side=draw.side,
        notional_vnd=Decimal(str(int(draw.notional_vnd))),
        quantity=None,
        limit_px=None,
        rho=rho,
        as_of=as_of if isinstance(as_of, datetime) else draw.decision_ts,
        book=pbook,
        adv20_vnd=adv,
        sigma_d=sig,
        ev=ev,
        integrity=IntegrityContext(available=False),
        feed_health=None,
        portfolio=None,
        limits=limits,
        fees=fees,
        portfolio_id="research",
        universe=[draw.symbol],
    )
    if result.overall == "WARN":
        draw.gate_overall = "WARN"
    elif result.overall == "REJECT":
        draw.gate_overall = "REJECT"
    else:
        draw.gate_overall = "PASS"
    draw.i_lo, draw.i_hi = float(result.impact_bps[0]), float(result.impact_bps[1])
    draw.minutes = result.minutes
    draw.forecast_hash = result.result_hash
    snap = _analytics_book(quote)
    mid = _mid_from_snap(snap) if snap else Decimal(1)
    draw.p_dec = mid
    draw.p_arr = mid
    p_ref = mid
    if pbook and draw.side == "BUY" and pbook.asks:
        p_ref = pbook.asks[0].px
    elif pbook and draw.side == "SELL" and pbook.bids:
        p_ref = pbook.bids[0].px
    if adv and adv > 0 and result.Q > 0:
        draw.participation = float(Decimal(result.Q) * p_ref / adv)
    else:
        draw.participation = 0.0
    draw.order = SimOrderState(
        order_id=draw.draw_id,
        symbol=draw.symbol,
        side=draw.side,
        qty=max(result.Q, 0),
        limit_px=None,
        rho=rho,
        arrival_ts=draw.decision_ts,
        decision_ts=draw.decision_ts,
        status="WORKING",
        research_mode=True,
        gate_overall=str(draw.gate_overall),
        ceil_px=pbook.ceil_px if pbook else None,
        floor_px=pbook.floor_px if pbook else None,
        p_dec=mid,
        p_arr=mid,
    )
    draw.attached = True


def replay_date(
    *,
    session_date: str,
    bronze_root: Path,
    draws: list[_Draw],
    limits: Any,
    fees: Any,
    rho: float,
    hist: dict[str, tuple[Decimal | None, float | None]],
) -> None:
    """One accepted-stream pass: attach F006 at decision, fill research orders."""
    from undercurrent.engine.foreign_flow_module import is_equity_symbol
    from undercurrent.store.pipeline import run_pipeline

    by_sym: dict[str, list[_Draw]] = {}
    for d in draws:
        by_sym.setdefault(d.symbol, []).append(d)
    prev: dict[str, _PrevFrame] = {}
    in_cont = False
    fee_r = float(fees.buy_fee_rate)
    tax_r = float(fees.sell_tax_rate)

    def on_accepted(**kwargs: Any) -> None:
        nonlocal in_cont
        quote = kwargs.get("quote")
        if quote is None:
            return
        symbol = str(quote.symbol)
        if not is_equity_symbol(symbol):
            return
        ts = quote.recv_ts
        phase = session_phase_at("HOSE", ts) or str(getattr(quote, "phase", "") or "")
        cont = is_continuous_phase(phase)
        if in_cont and not cont:
            prev.clear()
        in_cont = cont
        if not cont:
            return
        snap = _analytics_book(quote)
        if snap is None:
            return
        cum = int(getattr(quote, "cum_vol", 0) or 0)
        # Attach pending draws whose decision ≤ now
        for draw in by_sym.get(symbol, []):
            if draw.attached or draw.decision_ts > ts:
                continue
            adv, sig = hist.get(symbol, (None, None))
            _attach_draw(
                draw,
                quote=quote,
                phase=phase,
                limits=limits,
                fees=fees,
                adv=adv,
                sig=sig,
                rho=rho,
            )
        # Advance intervals
        pf = prev.get(symbol)
        if pf is not None:
            dv = delta_v_market(cum0=pf.cum_vol, cum1=cum)
            ctx = IntervalContext(
                t0=pf.ts,
                t1=ts,
                delta_v=dv,
                phase=phase,
                snap0=pf.snap,
                snap1=snap,
                exec_at_price={},
            )
            for draw in by_sym.get(symbol, []):
                o = draw.order
                if o is None or o.status != "WORKING":
                    continue
                if o.arrival_ts > pf.ts:
                    continue
                advance_order_on_interval(
                    o,
                    ctx,
                    fee_rate=fee_r,
                    tax_rate=tax_r if o.side == "SELL" else 0.0,
                    pool=None,
                )
                draw.mid_end = _mid_from_snap(snap)
        prev[symbol] = _PrevFrame(ts=ts, cum_vol=cum, snap=snap, phase=phase)

    code, _state, _issues = run_pipeline(
        session_date=session_date,
        bronze_root=bronze_root,
        provider="NEO",
        dry_run=True,
        bars_enabled=True,
        on_accepted=on_accepted,
    )
    if code not in (0,):
        # still finalize whatever attached
        pass
    for draw in draws:
        o = draw.order
        if o is None:
            continue
        if o.status == "WORKING":
            end_session(o)
        if draw.mid_end <= 0:
            draw.mid_end = draw.p_dec or Decimal(1)


def _load_pull_windows_for_date(session_date: str) -> list[PullWindow]:
    """Best-effort: F005 PULL events already persisted for this session."""
    try:
        from sqlalchemy import text

        from undercurrent.store.db import make_engine

        eng = make_engine()
        with eng.connect() as conn:
            rows = conn.execute(
                text(
                    """
                    SELECT symbol, side, price, details
                    FROM analytics.book_event
                    WHERE session_date = CAST(:d AS date) AND kind = 'PULL'
                    """
                ),
                {"d": session_date},
            ).mappings().all()
        events: list[dict[str, Any]] = []
        for r in rows:
            details = r["details"]
            if isinstance(details, str):
                try:
                    details = json.loads(details)
                except json.JSONDecodeError:
                    details = {}
            if not isinstance(details, dict):
                details = {}
            events.append(
                {
                    "kind": "PULL",
                    "symbol": r["symbol"],
                    "side": r["side"],
                    "price": r["price"],
                    "details": details,
                }
            )
        return pull_windows_from_events(events)
    except Exception:  # noqa: BLE001
        return []


def draws_to_samples(
    draws: list[_Draw],
    *,
    pulls_by_date: dict[str, list[PullWindow]] | None = None,
) -> list[SampleOrder]:
    out: list[SampleOrder] = []
    pulls_by_date = pulls_by_date or {}
    for d in draws:
        o = d.order
        if o is None or o.qty <= 0:
            continue
        status: Literal["FILLED", "PARTIAL_EOD"] = (
            "FILLED" if o.status == "FILLED" else "PARTIAL_EOD"
        )
        finalize_phantom_split(o, pulls_by_date.get(d.session_date) or [])
        tca = build_tca(
            side=d.side,
            qty=o.qty,
            fills=o.fills,
            p_dec=d.p_dec or Decimal(1),
            p_arr=d.p_arr or d.p_dec or Decimal(1),
            p_end=d.mid_end or d.p_dec or Decimal(1),
            status=status,
            phantom_refused_qty=o.phantom_refused_qty,
            phantom_refused_vnd=o.phantom_refused_vnd,
            refused_at_pull_qty=o.refused_at_pull_qty,
            refused_at_pull_vnd=o.refused_at_pull_vnd,
            refused_cancel_qty=o.refused_cancel_qty,
            refused_cancel_vnd=o.refused_cancel_vnd,
            forecast_impact_bps=(d.i_lo, d.i_hi),
            forecast_result_hash=d.forecast_hash,
        )
        is_bps = float(tca.IS_bps) if tca.IS_bps is not None else 0.0
        pull_q = int(o.refused_at_pull_qty)
        cancel_q = int(o.refused_cancel_qty)
        filled = int(o.filled_qty)
        pull_share = refused_share_pct(
            refused_qty=pull_q,
            filled_qty=filled,
            refused_at_pull_qty=pull_q,
            refused_cancel_qty=cancel_q,
        )
        cancel_share = refused_share_pct(
            refused_qty=cancel_q,
            filled_qty=filled,
            refused_at_pull_qty=pull_q,
            refused_cancel_qty=cancel_q,
        )
        out.append(
            SampleOrder(
                notional_vnd=d.notional_vnd,
                participation=d.participation,
                gate_overall=d.gate_overall,
                is_bps=is_bps,
                i_lo=d.i_lo,
                i_hi=d.i_hi,
                symbol=d.symbol,
                side=d.side,
                session_date=d.session_date,
                decision_ts=d.decision_ts.isoformat(),
                minutes=d.minutes,
                status=status,
                filled_qty=filled,
                phantom_refused_qty=o.phantom_refused_qty,
                refused_at_pull_qty=pull_q,
                refused_cancel_qty=cancel_q,
                refused_at_pull_vnd=str(o.refused_at_pull_vnd),
                refused_cancel_vnd=str(o.refused_cancel_vnd),
                refused_at_pull_share_pct=pull_share,
                refused_cancel_share_pct=cancel_share,
                tca_hash=tca.tca_hash,
                forecast_result_hash=d.forecast_hash,
            )
        )
        # stash full tca on sample via attribute for JSON
        out[-1].__dict__["_tca"] = tca_to_dict(tca)
    return out


def run_batch(
    *,
    dates: list[str],
    n: int,
    seed: int,
    bronze_root: Path,
    out_dir: Path,
) -> tuple[Path, Path]:
    rng = random.Random(seed)
    from undercurrent.bars.grid import read_conn_universe

    universe_by_date: dict[str, list[str]] = {}
    for d_s in dates:
        detail = read_conn_universe(bronze_root, d_s)
        eqs = [str(x).upper() for x in (detail or {}).get("equities") or []]
        universe_by_date[d_s] = eqs
        if not eqs:
            msg = f"no equities universe for {d_s} under {bronze_root}"
            raise SystemExit(msg)

    limits = load_limits(Path("configs/limits.yaml"))
    fees = load_fees(Path("configs/fees.yaml"))
    rho = float(limits.participation_rate)

    hist: dict[str, tuple[Decimal | None, float | None]] = {}
    try:
        from undercurrent.bars.baseline import adv20_vnd, sigma_d
        from undercurrent.store.db import make_engine

        eng = make_engine()
        with eng.connect() as conn:
            for d_s, syms in universe_by_date.items():
                d = date.fromisoformat(d_s)
                for sym in syms:
                    if sym in hist:
                        continue
                    a = adv20_vnd(conn, symbol=sym, asof=d)
                    s = sigma_d(conn, symbol=sym, asof=d)
                    hist[sym] = (
                        Decimal(str(a)) if a is not None else None,
                        s,
                    )
    except Exception:  # noqa: BLE001
        hist = {}

    draws = sample_draws(rng, dates=dates, n=n, universe_by_date=universe_by_date)
    by_date: dict[str, list[_Draw]] = {}
    for dr in draws:
        by_date.setdefault(dr.session_date, []).append(dr)

    pulls_by_date: dict[str, list[PullWindow]] = {}
    for d_s, day_draws in by_date.items():
        replay_date(
            session_date=d_s,
            bronze_root=bronze_root,
            draws=day_draws,
            limits=limits,
            fees=fees,
            rho=rho,
            hist=hist,
        )
        pulls_by_date[d_s] = _load_pull_windows_for_date(d_s)

    samples = draws_to_samples(draws, pulls_by_date=pulls_by_date)
    primary = accuracy_table(samples, by="participation")
    secondary = accuracy_table(samples, by="notional")
    md = render_report(
        dates=dates, primary=primary, secondary=secondary, seed=seed, n=n
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = _report_stem(dates, seed)
    md_path = out_dir / f"{stem}.md"
    json_path = out_dir / f"{stem}.json"
    md_path.write_text(md, encoding="utf-8")
    order_rows: list[dict[str, Any]] = []
    for sample in samples:
        row: dict[str, Any] = {
            "symbol": sample.symbol,
            "side": sample.side,
            "session_date": sample.session_date,
            "decision_ts": sample.decision_ts,
            "notional_vnd": sample.notional_vnd,
            "participation": sample.participation,
            "gate_overall": sample.gate_overall,
            "impact_bps": [sample.i_lo, sample.i_hi],
            "minutes": sample.minutes,
            "is_bps": sample.is_bps,
            "status": sample.status,
            "filled_qty": sample.filled_qty,
            "phantom_refused_qty": sample.phantom_refused_qty,
            "refused_at_pull_qty": sample.refused_at_pull_qty,
            "refused_cancel_qty": sample.refused_cancel_qty,
            "refused_at_pull_vnd": sample.refused_at_pull_vnd,
            "refused_cancel_vnd": sample.refused_cancel_vnd,
            "refused_at_pull_share_pct": sample.refused_at_pull_share_pct,
            "refused_cancel_share_pct": sample.refused_cancel_share_pct,
            "tca_hash": sample.tca_hash,
            "forecast_result_hash": sample.forecast_result_hash,
        }
        extra = sample.__dict__.get("_tca")
        if extra:
            row["tca"] = extra
        order_rows.append(row)
    payload: dict[str, Any] = {
        "dates": dates,
        "n": n,
        "seed": seed,
        "primary_hash": table_hash(primary),
        "secondary_hash": table_hash(secondary),
        "open_loop_bias_note": OPEN_LOOP_BIAS_NOTE,
        "preliminary": len(dates) < 5,
        "primary": [asdict(r) for r in primary],
        "secondary": [asdict(r) for r in secondary],
        "orders": order_rows,
        "disclaimer": "Công cụ phân tích học thuật, không phải khuyến nghị đầu tư.",
    }
    json_path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    return md_path, json_path


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(
        description="F007 research batch_eval (§S4): total n draws across --dates"
    )
    p.add_argument("--dates", required=True, help="Comma-separated session dates")
    p.add_argument("--n", type=int, default=100, help="Total orders to draw across dates")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--bronze-root", default="./bronze")
    p.add_argument("--out", default="reports/tca")
    args = p.parse_args(argv)
    dates = [d.strip() for d in args.dates.split(",") if d.strip()]
    bronze = Path(args.bronze_root)
    try:
        md_path, json_path = run_batch(
            dates=dates,
            n=args.n,
            seed=args.seed,
            bronze_root=bronze,
            out_dir=Path(args.out),
        )
    except SystemExit as e:
        print(str(e), file=sys.stderr)
        raise
    print(md_path.read_text(encoding="utf-8"))
    print(f"wrote {md_path} + {json_path.name}", file=sys.stderr)


if __name__ == "__main__":
    main()
