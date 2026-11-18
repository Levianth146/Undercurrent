"""F003 engine CLI — REPLAY/LIVE Source → pipeline → bars → audit."""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Iterator
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import yaml

from undercurrent.bars.builder import BarBuilder, BarRow
from undercurrent.bars.grid import read_conn_universe, resolve_universe
from undercurrent.bars.instruments import spec_for_symbol
from undercurrent.common.clock import EventClock
from undercurrent.common.settings import get_settings
from undercurrent.engine.book_integrity_module import BookIntegrityModule
from undercurrent.engine.foreign_flow_module import ForeignFlowModule
from undercurrent.engine.futures_context import build_futures_context
from undercurrent.engine.run_id import bars_hash, config_hash, git_sha, make_run_id
from undercurrent.engine.sim_execution_module import SimExecutionModule
from undercurrent.engine.state import live_running_for_date, upsert_engine_state
from undercurrent.execution.pretrade import load_fees, load_limits
from undercurrent.market_rules.loader import load_market_rules
from undercurrent.market_rules.rules import is_continuous_phase, session_phase_at
from undercurrent.risk.portfolio import SimPortfolioProvider
from undercurrent.store.bronze_reader import BronzeRecord, iter_bronze_merged
from undercurrent.store.db import make_engine
from undercurrent.store.pipeline import run_pipeline
from undercurrent.store.repositories import (
    append_engine_run_audit,
    book_events_alerts_hash,
    insert_issues,
    load_sigma_d_by_symbol,
    metrics_alerts_hash,
    replace_alerts_for_config,
    replace_bars_for_config,
    replace_book_events_for_config,
    replace_book_metrics_for_config,
    replace_metrics_for_config,
)


def _load_sim_orders_for_mode(
    sim_mod: SimExecutionModule,
    *,
    mode: str,
    session_date: date,
    config_hash_s: str,
    default_rho: float,
    fee_rate: float,
) -> None:
    """Load sim orders for engine mode (REPLAY recompute vs LIVE WORKING-only).

    REPLAY: reset every non-research order with decision_ts on ``session_date``
    (any fillable status), clear prior fills for ``config_hash_s``, re-simulate.
    Also continue overnight WORKING (decision_ts < D) without resetting prior fills.
    LIVE: WORKING non-research only. No-op if DB unavailable.
    """
    from undercurrent.execution.replay_semantics import (
        clear_order_results_for_replay,
        prepare_sim_orders_for_engine,
        reset_order_state_for_replay,
        session_date_of_order,
        sort_orders_for_sim,
    )
    from undercurrent.risk.portfolio_ledger import session_start
    from undercurrent.store import repositories as repos

    try:
        eng_load = make_engine()
        with eng_load.begin() as conn:
            states = prepare_sim_orders_for_engine(
                conn,
                mode=mode,  # type: ignore[arg-type]
                session_date=session_date,
                fee_rate=fee_rate,
                default_rho=default_rho,
            )
            day_ids = {s.order_id for s in states}
            if mode == "REPLAY" and states:
                clear_order_results_for_replay(
                    conn,
                    order_ids=[s.order_id for s in states],
                    config_hash=config_hash_s,
                )
                for s in states:
                    repos.update_sim_order(
                        conn,
                        s.order_id,
                        {
                            "status": "WORKING",
                            "tca": None,
                            "reserve_cash_vnd": s.reserve_cash_vnd,
                            "reserve_qty": s.reserve_qty,
                        },
                    )
            # Overnight WORKING: continue across days (reserves already on ledger)
            if mode == "REPLAY":
                start = session_start(session_date)
                overnight_rows = repos.load_working_reserves_before(
                    conn, before=start, portfolio_id=None
                )
                prior_fills = repos.load_ledger_fills(
                    conn,
                    config_hash=config_hash_s,
                    before=start,
                    portfolio_id=None,
                )
                filled_by_oid: dict[int, int] = {}
                for f in prior_fills:
                    oid_f = int(f["order_id"])
                    filled_by_oid[oid_f] = filled_by_oid.get(oid_f, 0) + int(f["qty"])
                overnight_ids: list[int] = []
                for row in overnight_rows:
                    oid = int(row["order_id"])
                    if oid in day_ids:
                        continue
                    row_full = dict(row)
                    row_full.setdefault("status", "WORKING")
                    row_full.setdefault("research_mode", False)
                    row_full.setdefault("pretrade", {})
                    st = reset_order_state_for_replay(
                        row_full, fee_rate=fee_rate, default_rho=default_rho
                    )
                    st.filled_qty = filled_by_oid.get(oid, 0)
                    overnight_ids.append(oid)
                    states.append(st)
                    day_ids.add(oid)
                if overnight_ids:
                    repos.clear_session_fills_for_orders(
                        conn,
                        order_ids=overnight_ids,
                        config_hash=config_hash_s,
                        session_start_ts=start,
                    )
                states = sort_orders_for_sim(states)

            for s in states:
                sim_mod.register(s)
                # Day-D resets need reserves applied; overnight already on ledger
                on_day = session_date_of_order(s) == session_date
                if (
                    sim_mod.portfolio is not None
                    and not s.research_mode
                    and (mode == "LIVE" or on_day)
                ):
                    if s.side == "BUY" and s.reserve_cash_vnd > 0:
                        sim_mod.portfolio.reserve_buy(s.order_id, s.reserve_cash_vnd)
                    elif s.side == "SELL" and s.reserve_qty > 0:
                        sim_mod.portfolio.reserve_sell(s.order_id, s.symbol, s.reserve_qty)
    except Exception:  # noqa: BLE001
        return


def _load_sim_portfolio_ledger(
    *,
    session_date: date,
    config_hash_s: str,
    portfolio_id: int | None,
) -> SimPortfolioProvider:
    """Opening ledger for D; falls back to YAML seed if DB unavailable."""
    init = Path("configs") / "portfolio_init.yaml"
    try:
        from undercurrent.risk.portfolio_ledger import load_provider_for_session

        eng = make_engine()
        with eng.connect() as conn:
            return load_provider_for_session(
                conn,
                session_date=session_date,
                config_hash=config_hash_s,
                init_path=init,
                portfolio_id=portfolio_id,
            )
    except Exception:  # noqa: BLE001
        port = SimPortfolioProvider(init)
        port.load()
        return port


def _print_portfolio_open(port: SimPortfolioProvider, *, session_date: date) -> None:
    view = port.get()
    if view is None:
        print(f"portfolio_open date={session_date} status=MISSING")
        return
    holdings = ", ".join(
        f"{h.symbol}:settled={h.settled_qty}/unsettled={h.unsettled_qty}" for h in view.holdings
    )
    print(
        f"portfolio_open date={session_date} cash={view.cash_vnd} "
        f"unsettled_cash={view.unsettled_cash_vnd} "
        f"buy_reserves={view.open_buy_reserves_vnd} "
        f"holdings=[{holdings}]"
    )


def _warn_stale_later_dates(
    *,
    session_date: date,
    config_hash_s: str,
    portfolio_id: int | None,
) -> list[date]:
    from undercurrent.risk.portfolio_ledger import format_stale_replay_warning
    from undercurrent.store import repositories as repos

    try:
        eng = make_engine()
        with eng.connect() as conn:
            stale = list(
                repos.list_sim_session_dates_after(
                    conn,
                    after=session_date,
                    config_hash=config_hash_s,
                    portfolio_id=portfolio_id,
                )
            )
    except Exception:  # noqa: BLE001
        return []
    msg = format_stale_replay_warning(stale)
    if msg:
        print(msg)
    return stale


def _resolve_sim_portfolio_id() -> int | None:
    """Numeric risk.portfolio id from portfolio_init.yaml (same as CLI --submit)."""
    from undercurrent.store import repositories as repos

    path = Path("configs") / "portfolio_init.yaml"
    if not path.is_file():
        return None
    try:
        eng = make_engine()
        with eng.begin() as conn:
            pid, _code = repos.ensure_sim_portfolio(conn, path)
            return int(pid)
    except Exception as exc:  # noqa: BLE001
        print(f"sim portfolio resolve warning: {exc}", file=sys.stderr)
        return None


def _persist_isolated(
    eng: Any,
    *,
    name: str,
    fn: Any,
) -> bool:
    """Run one persist module in its own transaction; never poison siblings."""
    try:
        with eng.begin() as conn:
            fn(conn)
        return True
    except Exception as exc:  # noqa: BLE001
        print(f"persist failed [{name}]: {exc}", file=sys.stderr)
        return False


def persist_sim_results(
    conn: Any,
    sim_mod: SimExecutionModule,
    *,
    config_hash_s: str = "",
) -> None:
    """Write sim fills / order status+TCA / portfolio snapshots (one txn).

    Fills are replaced per (order_id, config_hash) like analytics.bar — never
    appended on re-REPLAY.
    """
    from undercurrent.execution.replay_semantics import replace_sim_fills_for_config
    from undercurrent.store import repositories as repos

    fills_by_oid: dict[int, list[dict[str, Any]]] = {}
    for oid, sl in sim_mod.fills_log:
        fills_by_oid.setdefault(oid, []).append(
            {
                "order_id": oid,
                "ts": sl.ts,
                "px": sl.px,
                "qty": sl.qty,
                "fee_vnd": sl.fee_vnd,
                "config_hash": config_hash_s,
            }
        )
    for oid in sim_mod.orders:
        replace_sim_fills_for_config(
            conn,
            order_id=oid,
            config_hash=config_hash_s,
            fills=fills_by_oid.get(oid, []),
        )
    for oid, order in sim_mod.orders.items():
        fields: dict[str, Any] = {
            "status": order.status,
            "reserve_cash_vnd": order.reserve_cash_vnd,
            "reserve_qty": order.reserve_qty,
        }
        tca = sim_mod.tca_by_order.get(oid)
        if tca is not None:
            fields["tca"] = json.dumps(tca)
        repos.update_sim_order(conn, oid, fields)
    for snap in sim_mod.snapshots:
        # Guard: BIGINT portfolio_id only
        pid = snap.get("portfolio_id")
        if pid is None or pid == 0 or isinstance(pid, str):
            continue
        repos.insert_portfolio_snapshot(conn, snap)


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="undercurrent-engine")
    p.add_argument("--date", required=True, help="YYYY-MM-DD")
    p.add_argument("--mode", default="REPLAY", choices=["REPLAY", "LIVE"])
    p.add_argument("--speed", type=int, default=0, choices=[0, 1, 10])
    p.add_argument("--bronze-root", default=None)
    p.add_argument("--bars", default=True, action=argparse.BooleanOptionalAction)
    p.add_argument("--config", default=None)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument(
        "--cascade",
        action="store_true",
        help="After REPLAY of D, re-run stale later session dates in order",
    )
    return p.parse_args(argv)


def _load_analytics(path: Path) -> dict[str, Any]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return raw if isinstance(raw, dict) else {}


def _dec(v: Any) -> float | None:
    if v is None:
        return None
    if isinstance(v, Decimal):
        return float(v)
    return float(v)


def _bar_row_dict(row: BarRow, *, config_hash_s: str) -> dict[str, Any]:
    return {
        "bar_end": row.bar_end,
        "symbol": row.symbol,
        "bar_sec": row.bar_sec,
        "session_date": row.session_date,
        "slot": row.slot,
        "config_hash": config_hash_s,
        "last_px": row.last_px,
        "mid_px": row.mid_px,
        "vol": row.vol,
        "val": row.val,
        "f_buy_val": row.f_buy_val,
        "f_sell_val": row.f_sell_val,
        "spread_ticks_twa": row.spread_ticks_twa,
        "depth_bid_vnd_twa": row.depth_bid_vnd_twa,
        "depth_ask_vnd_twa": row.depth_ask_vnd_twa,
        "obi_twa": row.obi_twa,
        "wobi_twa": row.wobi_twa,
        "ofi": row.ofi,
        "cancel_bid": row.cancel_bid,
        "cancel_ask": row.cancel_ask,
        "exec_bid": row.exec_bid,
        "exec_ask": row.exec_ask,
        "open_interest": row.open_interest,
        "n_snapshots": row.n_snapshots,
        "quality_flags": list(row.quality_flags),
    }


def _pace_sleep(prev: datetime | None, ts: datetime, *, speed: int) -> None:
    """Sleep before processing: Δevent_time / SPEED; SPEED=0 → none."""
    if speed <= 0 or prev is None:
        return
    delta = (ts - prev).total_seconds()
    if delta > 0:
        time.sleep(delta / float(speed))


def _paced_records(
    root: Path,
    session_date: str,
    *,
    speed: int,
    clock: EventClock,
) -> Iterator[BronzeRecord]:
    """Single-pass merge with SPEED pacing interleaved (no list materialization)."""
    prev: datetime | None = None
    for rec in iter_bronze_merged(root, session_date, provider="NEO"):
        _pace_sleep(prev, rec.recv_ts, speed=speed)
        try:
            clock.advance(rec.recv_ts)
        except ValueError:
            pass
        prev = rec.recv_ts
        yield rec


def _bar_summary_line(row: BarRow) -> str:
    payload = {
        "symbol": row.symbol,
        "bar_sec": row.bar_sec,
        "bar_end": row.bar_end.isoformat(),
        "slot": row.slot,
        "last_px": row.last_px,
        "vol": row.vol,
        "val": row.val,
        "f_buy_val": row.f_buy_val,
        "f_sell_val": row.f_sell_val,
        "spread_ticks_twa": row.spread_ticks_twa,
        "n_snapshots": row.n_snapshots,
        "quality_flags": row.quality_flags,
        "open_interest": row.open_interest,
        "market": row.market,
    }
    return json.dumps(payload, default=str)


def run_engine(args: argparse.Namespace) -> int:
    settings = get_settings()
    root = Path(args.bronze_root) if args.bronze_root else Path(settings.bronze_dir)
    if not root.exists():
        print(f"bronze missing: {root}", file=sys.stderr)
        return 3

    cfg_path = Path(args.config) if args.config else Path(settings.analytics_config)
    mr_path = Path(settings.market_rules_config)
    analytics = _load_analytics(cfg_path)
    rules = load_market_rules(str(mr_path))
    bars_cfg = analytics.get("bars") or {}
    bar_seconds = list(bars_cfg.get("seconds") or [15, 60])
    feed_gap_sec = int(bars_cfg.get("feed_gap_sec") or settings.stall_threshold_sec)
    extra = list(analytics.get("extra_equities") or [])

    gsha = git_sha()
    chash = config_hash(cfg_path, mr_path)
    run_id = make_run_id(mode=args.mode, session_date=args.date, git=gsha, cfg_hash=chash)
    d = date.fromisoformat(args.date)

    conn_detail = read_conn_universe(root, args.date)
    conn_syms: list[str] | None = None
    fus_norm: list[str] = []
    if conn_detail is not None:
        eqs = [str(x) for x in (conn_detail.get("equities") or []) if x]
        fus = list(conn_detail.get("futures") or [])
        # futures detail may be list[str] or list[dict]
        for x in fus:
            if isinstance(x, dict):
                code = x.get("code") or x.get("symbol")
                if code:
                    fus_norm.append(str(code))
            else:
                fus_norm.append(str(x))
        conn_syms = eqs + fus_norm

    inferred_seed: set[str] = set()
    universe, universe_src = resolve_universe(
        conn_universe=conn_syms,
        inferred_symbols=inferred_seed,
        extra_equities=extra,
    )
    if universe_src == "INFERRED":
        universe_src = "UNIVERSE_INFERRED"

    specs = {s: spec_for_symbol(s, config=rules) for s in universe}
    builder = BarBuilder(
        session_date=d,
        universe=universe,
        bar_seconds=bar_seconds,
        feed_gap_sec=feed_gap_sec,
        symbol_specs=specs,
        market_rules=rules,
    )
    book_mod = BookIntegrityModule(
        session_date=d,
        config_hash=chash,
        run_id=run_id,
        analytics=analytics,
        market_rules=rules,
    )
    # F007 sim execution — WORKING orders + minute portfolio marks
    try:
        lim = load_limits(Path("configs/limits.yaml"))
        fees = load_fees(Path("configs/fees.yaml"))
        rho_p = float(lim.rho_portfolio or lim.participation_rate)
        fee_r = float(fees.buy_fee_rate)
        tax_r = float(fees.sell_tax_rate)
    except Exception:  # noqa: BLE001
        rho_p, fee_r, tax_r = 0.10, 0.0015, 0.001
    sim_portfolio_id = _resolve_sim_portfolio_id()
    sim_port = _load_sim_portfolio_ledger(
        session_date=d,
        config_hash_s=chash,
        portfolio_id=sim_portfolio_id,
    )
    # Opening ledger state (before day-D order reserves are applied)
    _print_portfolio_open(sim_port, session_date=d)
    sim_mod = SimExecutionModule(
        rho_portfolio=rho_p,
        fee_rate=fee_r,
        tax_rate=tax_r,
        portfolio=sim_port if sim_port.get() is not None else None,
        portfolio_id=int(sim_portfolio_id or 0),
    )
    _load_sim_orders_for_mode(
        sim_mod,
        mode=str(args.mode),
        session_date=d,
        config_hash_s=chash,
        default_rho=rho_p,
        fee_rate=fee_r,
    )
    if sim_mod.orders:
        print(
            f"sim_orders_loaded={len(sim_mod.orders)} mode={args.mode} "
            f"portfolio_id={sim_mod.portfolio_id}"
        )
    if str(args.mode) == "REPLAY":
        _warn_stale_later_dates(
            session_date=d,
            config_hash_s=chash,
            portfolio_id=sim_portfolio_id,
        )
    clock = EventClock()
    last_ts: datetime | None = None
    book_in_cont = False
    inferred: set[str] = set()
    room_asof: dict[str, tuple[float | None, float | None]] = {}

    def on_accepted(**kwargs: Any) -> None:
        nonlocal last_ts, book_in_cont
        quote = kwargs.get("quote")
        foreign = kwargs.get("foreign")
        future = kwargs.get("future")
        if foreign is not None:
            rr = getattr(foreign, "room_remaining", None)
            rt = getattr(foreign, "room_total", None)
            if rr is not None or rt is not None:
                prev = room_asof.get(foreign.symbol, (None, None))
                room_asof[foreign.symbol] = (
                    float(rr) if rr is not None else prev[0],
                    float(rt) if rt is not None else prev[1],
                )
        if quote is not None:
            inferred.add(quote.symbol)
            builder.ensure_symbol(quote.symbol, last_px=_dec(quote.last_px))
            fb = getattr(foreign, "cum_buy_vol", None) if foreign is not None else None
            fs = getattr(foreign, "cum_sell_vol", None) if foreign is not None else None
            clock_ph = session_phase_at("HOSE", quote.recv_ts, config=rules) or ""
            cont = is_continuous_phase(clock_ph, config=rules)
            # Leaving CONT (lunch / ATC): censor open sweeps — never carry τ across break
            if book_in_cont and not cont:
                book_mod.end_session_phase(ts=last_ts or quote.recv_ts)
                # §S1: BREAK pauses; ATC finalizes (phase from clock)
                sim_mod.end_session_phase(ts=last_ts or quote.recv_ts, phase=clock_ph)
            builder.on_quote(
                symbol=quote.symbol,
                ts=quote.recv_ts,
                cum_vol=quote.cum_vol,
                cum_val=_dec(quote.cum_val),
                f_buy_vol=fb,
                f_sell_vol=fs,
                last_px=_dec(quote.last_px),
                quote=quote,
                phase_cont=cont,
            )
            if cont:
                book_mod.on_quote_frame(
                    symbol=quote.symbol,
                    quote=quote,
                    ts=quote.recv_ts,
                    phase=clock_ph,
                    exchange="HOSE",
                )
            sim_mod.on_quote_frame(
                symbol=quote.symbol,
                quote=quote,
                ts=quote.recv_ts,
                phase=clock_ph,
            )
            book_in_cont = cont
            last_ts = quote.recv_ts
        if future is not None:
            inferred.add(future.symbol)
            builder.ensure_symbol(future.symbol, last_px=_dec(future.last_px))
            # FU CONT window from market rules (09:00); grid is FU, not HOSE
            clock_ph = session_phase_at("FU", future.recv_ts, config=rules) or ""
            cont = is_continuous_phase(clock_ph, config=rules)
            fb = getattr(foreign, "cum_buy_vol", None) if foreign is not None else None
            fs = getattr(foreign, "cum_sell_vol", None) if foreign is not None else None
            builder.on_quote(
                symbol=future.symbol,
                ts=future.recv_ts,
                cum_vol=future.cum_vol,
                cum_val=_dec(future.cum_val),
                f_buy_vol=fb,
                f_sell_vol=fs,
                last_px=_dec(future.last_px),
                quote=future,
                open_interest=future.open_interest,
                phase_cont=cont,
            )
            if cont:
                book_mod.on_quote_frame(
                    symbol=future.symbol,
                    quote=future,
                    ts=future.recv_ts,
                    phase=clock_ph,
                    exchange="HNX_DERIV",
                )
            last_ts = future.recv_ts

    speed = int(args.speed) if args.mode == "REPLAY" else 0
    code, state, issues = run_pipeline(
        session_date=args.date,
        bronze_root=root,
        provider="NEO",
        dry_run=args.dry_run,
        run_id=run_id,
        bars_enabled=bool(args.bars),
        records=_paced_records(root, args.date, speed=speed, clock=clock),
        on_accepted=on_accepted if args.bars else None,
    )
    if code != 0:
        return code
    _ = issues  # pipeline issues already flushed; bar DQ inserted below if not dry-run

    if not args.bars:
        print(f"engine mode={args.mode} run_id={run_id} bars=off frames={state.frames_seen}")
        return 0

    if not conn_syms:
        for s in sorted(inferred):
            builder.ensure_symbol(s)
        universe_src = "UNIVERSE_INFERRED"

    final_ts = last_ts or clock.now
    if final_ts is not None:
        builder.finish(final_ts)
    # End of feed: close any still-open sweeps (CONT_PM → ATC / session end)
    if book_in_cont and final_ts is not None:
        book_mod.end_session_phase(ts=final_ts)
        sim_mod.end_session_phase(ts=final_ts, finalize=True)
        book_in_cont = False
    elif final_ts is not None:
        sim_mod.end_session_phase(ts=final_ts, finalize=True)
    # Apply F005 PULL windows and rewrite TCA with at_pull / cancel split
    sim_mod.set_pull_events(book_mod.events)
    sim_mod.rewrite_all_tca()

    ordered = sorted(builder.closed, key=lambda r: (r.symbol, r.bar_sec, r.bar_end.isoformat()))
    dicts = [_bar_row_dict(r, config_hash_s=chash) for r in ordered]
    hash_rows: list[dict[str, object]] = [
        {k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in row.items()}
        for row in dicts
    ]

    def _sort_key(r: dict[str, object]) -> tuple[str, int, str]:
        return str(r["symbol"]), int(str(r["bar_sec"])), str(r["bar_end"])

    hash_rows.sort(key=_sort_key)
    bhash = bars_hash(hash_rows)

    n_hpg = sum(1 for r in ordered if r.symbol == "HPG")
    n_fu = sum(1 for r in ordered if r.symbol == "41I1GB000")
    traded = sum(1 for r in ordered if (r.vol or 0) > 0)
    n_seed = sum(1 for i in builder.dq_issues if i.issue_type == "FOREIGN_SEED_LATE")
    print(
        f"engine mode={args.mode} run_id={run_id} clock={clock.now} "
        f"frames={state.frames_seen} bars={len(ordered)} traded_bars={traded} "
        f"bars_hash={bhash} universe={universe_src} "
        f"universe_n={len(builder.universe)} HPG_bars={n_hpg} FU_bars={n_fu} "
        f"FOREIGN_SEED_LATE={n_seed}"
    )

    # Module A on 60 s equity bars (FORMULAS §A1–§A11)
    sigma_d: dict[str, float] = {}
    try:
        eng_sigma = make_engine()
        with eng_sigma.connect() as conn:
            eq_syms = sorted({r.symbol for r in ordered if r.symbol[0].isalpha()})
            sigma_d = load_sigma_d_by_symbol(conn, session_date=d, symbols=eq_syms)
    except Exception as exc:  # noqa: BLE001
        print(f"sigma_d load warning: {exc}", file=sys.stderr)

    fut_ctx = build_futures_context(
        session_date=d,
        bronze_root=root,
        universe_futures=fus_norm,
        bars=ordered,
    )
    ff = ForeignFlowModule(
        session_date=d,
        config_hash=chash,
        run_id=run_id,
        analytics=analytics,
        sigma_d_by_symbol=sigma_d,
        room_asof=room_asof,
        futures_context=fut_ctx,
    )
    ff.process_bars(ordered)
    mahash = metrics_alerts_hash(ff.metrics, ff.alerts)
    sanity = ff.summary.line() if ff.summary else "module_a_sanity n/a"
    print(
        f"module_a metrics={len(ff.metrics)} alerts={len(ff.alerts)} metrics_alerts_hash={mahash}"
    )
    print(sanity)

    # Module B — bar-close CR/zCR/thin/τ/traps (snapshots already streamed)
    book_mod.process_bars(ordered)
    bhash_book = book_events_alerts_hash(book_mod.events, book_mod.metrics, book_mod.alerts)
    print(
        f"module_b metrics={len(book_mod.metrics)} events={len(book_mod.events)} "
        f"alerts={len(book_mod.alerts)} book_events_alerts_hash={bhash_book}"
    )
    print(book_mod.summary_line())

    # Always write Module B session report (dry-run included)
    try:
        from undercurrent.analytics.book_report import build_payload, render_markdown

        diag = book_mod.pull_diagnostics()
        payload = build_payload(
            session_date=args.date,
            alerts=book_mod.alerts,
            events=book_mod.events,
            metrics=book_mod.metrics,
            pull_diagnostics=diag,
        )
        md = render_markdown(
            session_date=args.date,
            rankings=payload["rankings"],
            warm=payload["warmup_traps"],
            validated=payload["validated_traps"],
            pulls=payload["pulls"],
            day_rows=payload["day_table"],
            pull_diagnostics=payload.get("pull_diagnostics"),
        )
        out = Path("reports/book")
        out.mkdir(parents=True, exist_ok=True)
        (out / f"{args.date}.md").write_text(md, encoding="utf-8")
        (out / f"{args.date}.json").write_text(
            json.dumps(payload, indent=2, default=str), encoding="utf-8"
        )
        print(f"book_report wrote {out / f'{args.date}.md'}")
        # Equity τ_lb median over closed sweeps (sanity)
        taus: list[float] = []
        for e in book_mod.events:
            if e.get("kind") != "SWEEP":
                continue
            raw_tau = (e.get("details") or {}).get("tau_lb")
            if raw_tau is not None:
                taus.append(float(raw_tau))
        if taus:
            st = sorted(taus)
            mid = st[len(st) // 2]
            tmax = st[-1]
            print(
                f"module_b_tau n={len(st)} median_tau_lb={mid:.3f}s min={st[0]:.3f} max={tmax:.3f}"
            )
            if tmax > 120.0 + 1e-9:
                print(
                    f"module_b_tau_ERROR max_tau_lb={tmax:.3f} exceeds §B9 120s cap",
                    file=sys.stderr,
                )
        pulls_n = sum(1 for e in book_mod.events if e.get("kind") == "PULL")
        print(f"module_b_pulls={pulls_n}")
        stale = book_mod.stale_book_counts()
        stale_n = sum(stale.values())
        print(f"module_b_stale_book={stale_n} symbols={len(stale)}")
    except Exception as exc:  # noqa: BLE001
        print(f"book_report warning: {exc}", file=sys.stderr)

    if args.dry_run:
        print(
            f"dry-run bars_hash={bhash} metrics_alerts_hash={mahash} "
            f"book_events_alerts_hash={bhash_book}"
        )
        for sym in ("HPG", "41I1GB000"):
            sample = next(
                (
                    r
                    for r in ordered
                    if r.symbol == sym and r.bar_sec == 60 and (r.f_buy_val or 0) > 0
                ),
                None,
            )
            if sample is None:
                sample = next(
                    (
                        r
                        for r in ordered
                        if r.symbol == sym and r.bar_sec == 60 and (r.vol or 0) > 0
                    ),
                    None,
                )
            if sample is None:
                sample = next(
                    (r for r in ordered if r.symbol == sym and r.bar_sec == 60),
                    None,
                )
            if sample is not None:
                print(f"sample_60s {sym}: {_bar_summary_line(sample)}")
            else:
                print(f"sample_60s {sym}: none")
        return 0

    eng = make_engine()
    # Refuse LIVE collision in its own short txn before module persists
    try:
        with eng.begin() as conn:
            if args.mode == "REPLAY" and live_running_for_date(conn, args.date):
                print("refused: LIVE run active for date", file=sys.stderr)
                return 5
    except Exception as exc:  # noqa: BLE001
        print(f"db failure (live check): {exc}", file=sys.stderr)
        return 4

    # Persist modules in separate transactions — one failure must not abort others
    ok_bars = _persist_isolated(
        eng,
        name="bars",
        fn=lambda c: replace_bars_for_config(c, session_date=d, config_hash=chash, rows=dicts),
    )

    def _persist_a(c: Any) -> None:
        replace_metrics_for_config(c, session_date=d, config_hash=chash, rows=ff.metrics)
        replace_alerts_for_config(c, session_date=d, config_hash=chash, rows=ff.alerts, module="A")

    def _persist_b(c: Any) -> None:
        replace_book_metrics_for_config(c, session_date=d, config_hash=chash, rows=book_mod.metrics)
        replace_book_events_for_config(
            c,
            session_date=d,
            config_hash=chash,
            run_id=run_id,
            rows=book_mod.events,
        )
        replace_alerts_for_config(
            c,
            session_date=d,
            config_hash=chash,
            rows=book_mod.alerts,
            module="B",
        )

    def _persist_state(c: Any) -> None:
        upsert_engine_state(
            c,
            run_id=run_id,
            mode=args.mode,
            clock_ts=clock.now,
            status="COMPLETE",
            details={
                "session_date": args.date,
                "config_hash": chash,
                "speed": args.speed,
                "universe_source": universe_src,
                "UNIVERSE_INFERRED": universe_src == "UNIVERSE_INFERRED",
            },
        )
        append_engine_run_audit(
            c,
            session_date=args.date,
            after_state={
                "run_id": run_id,
                "mode": args.mode,
                "session_date": args.date,
                "config_hash": chash,
                "git_sha": gsha,
                "bars_count": len(ordered),
                "bars_hash": bhash,
                "metrics_count": len(ff.metrics),
                "alerts_count": len(ff.alerts),
                "metrics_alerts_hash": mahash,
                "book_metrics_count": len(book_mod.metrics),
                "book_events_count": len(book_mod.events),
                "book_alerts_count": len(book_mod.alerts),
                "book_events_alerts_hash": bhash_book,
                "sim_orders": len(sim_mod.orders),
                "sim_fills": len(sim_mod.fills_log),
            },
        )

    ok_a = _persist_isolated(eng, name="module_a", fn=_persist_a)
    ok_b = _persist_isolated(eng, name="module_b", fn=_persist_b)
    ok_dq = True
    if builder.dq_issues:
        ok_dq = _persist_isolated(
            eng,
            name="dq_issues",
            fn=lambda c: insert_issues(c, builder.dq_issues, run_id=run_id),
        )
    ok_sim = _persist_isolated(
        eng,
        name="sim_execution",
        fn=lambda c: persist_sim_results(c, sim_mod, config_hash_s=chash),
    )
    ok_state = _persist_isolated(eng, name="engine_state_audit", fn=_persist_state)
    persist_flags = {
        "bars": ok_bars,
        "module_a": ok_a,
        "module_b": ok_b,
        "dq_issues": ok_dq,
        "sim_execution": ok_sim,
        "engine_state_audit": ok_state,
    }
    failed = [k for k, v in persist_flags.items() if not v]
    if failed:
        print(f"persist_partial_failure modules={failed}", file=sys.stderr)
    else:
        print("persist_ok all modules")
    if not ok_bars and not ok_a and not ok_b and not ok_state:
        return 4

    # Session report (FR-018)
    try:
        from undercurrent.analytics.foreign_report import run_report

        class _Args:
            date = args.date
            at = None
            out_dir = "reports/foreign"
            format = "both"

        sanity_payload = None
        if ff.summary is not None:
            sanity_payload = {
                "alerts_total": ff.summary.alerts_total,
                "alerts_per_symbol": ff.summary.alerts_per_symbol,
                "max_abs_z": ff.summary.max_abs_z,
                "max_s_pos": ff.summary.max_s_pos,
                "max_s_neg": ff.summary.max_s_neg,
            }
        run_report(_Args(), sanity=sanity_payload)  # type: ignore[arg-type]
    except Exception as exc:  # noqa: BLE001
        print(f"foreign_report warning: {exc}", file=sys.stderr)

    # REPLAY cascade: re-run stale later dates so ledger stays consistent
    if str(args.mode) == "REPLAY" and bool(getattr(args, "cascade", False)):
        later_dates = _warn_stale_later_dates(
            session_date=d,
            config_hash_s=chash,
            portfolio_id=sim_portfolio_id,
        )
        for later in later_dates:
            print(f"cascade REPLAY {later.isoformat()}")
            child = argparse.Namespace(**vars(args))
            child.date = later.isoformat()
            child.cascade = False  # only one level; dates already ordered
            rc = run_engine(child)
            if rc != 0:
                return rc

    return 0


def main(argv: list[str] | None = None) -> None:
    try:
        args = _parse_args(argv)
    except SystemExit as e:
        code = e.code if isinstance(e.code, int) else 2
        raise SystemExit(code) from e
    try:
        raise SystemExit(run_engine(args))
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001
        print(f"fatal: {exc}", file=sys.stderr)
        raise SystemExit(6) from exc


if __name__ == "__main__":
    main()
