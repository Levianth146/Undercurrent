"""CLI: undercurrent-pretrade — FORMULAS §C / contracts/cli.md."""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from collections import Counter
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal
from zoneinfo import ZoneInfo

from undercurrent.execution.format_out import fmt_pct, format_non_pass_checks, result_to_json
from undercurrent.execution.impact import BookLevel, build_ev_profile
from undercurrent.execution.integrity import active_engine_config_hash, load_integrity_context
from undercurrent.execution.pretrade import (
    BookSnapshot,
    IntegrityContext,
    PretradeError,
    PretradeResult,
    default_paths,
    load_fees,
    load_limits,
    pretrade,
    record,
)
from undercurrent.execution.pretrade_report import (
    build_payload,
    report_stem,
    row_from_result,
    write_report,
)
from undercurrent.risk.portfolio import YamlDemoPortfolioProvider

HCM = ZoneInfo("Asia/Ho_Chi_Minh")
DISCLAIMER = "Công cụ phân tích học thuật, không phải khuyến nghị đầu tư."


def _parse_as_of(s: str | None) -> datetime | None:
    if not s:
        return None
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=HCM)
    return dt


def _book_from_db(
    conn: Any,
    symbol: str,
    as_of: datetime,
    *,
    last_recv_ts: datetime | None = None,
) -> BookSnapshot | None:
    from undercurrent.store import repositories as repos

    row = repos.fetch_book_as_of(conn, symbol=symbol, as_of=as_of)
    if row is None:
        return None

    def lvl(px: Any, qty: Any) -> BookLevel | None:
        if px is None or qty is None:
            return None
        return BookLevel(px=Decimal(str(px)), qty=int(qty))

    bids = tuple(
        x
        for x in (
            lvl(row.get("bid_px_1"), row.get("bid_qty_1")),
            lvl(row.get("bid_px_2"), row.get("bid_qty_2")),
            lvl(row.get("bid_px_3"), row.get("bid_qty_3")),
        )
        if x is not None
    )
    asks = tuple(
        x
        for x in (
            lvl(row.get("ask_px_1"), row.get("ask_qty_1")),
            lvl(row.get("ask_px_2"), row.get("ask_qty_2")),
            lvl(row.get("ask_px_3"), row.get("ask_qty_3")),
        )
        if x is not None
    )
    ceil = Decimal(str(row["ceil_px"])) if row.get("ceil_px") is not None else None
    floor = Decimal(str(row["floor_px"])) if row.get("floor_px") is not None else None
    accepted_recv = row["recv_ts"]
    # Prefer bronze last-received (counts F002 dedup confirms); never older
    # than the accepted snapshot itself.
    fresh = last_recv_ts
    if fresh is not None and accepted_recv is not None and fresh < accepted_recv:
        fresh = accepted_recv
    return BookSnapshot(
        exchange_ts=row["exchange_ts"],
        recv_ts=accepted_recv,
        phase=str(row["phase"]),
        bids=bids,
        asks=asks,
        ceil_px=ceil,
        floor_px=floor,
        bronze_ref=row.get("bronze_ref"),
        last_recv_ts=fresh or accepted_recv,
    )


def _equities_from_universe(bronze_root: Path, session_date: str) -> list[str]:
    from undercurrent.bars.grid import read_conn_universe

    detail = read_conn_universe(bronze_root, session_date)
    if not detail:
        return []
    eqs = detail.get("equities")
    if not isinstance(eqs, list):
        return []
    return [str(s).upper() for s in eqs]


def _print_text(sym: str, result: PretradeResult, ms: float, *, single: bool) -> None:
    line = (
        f"{sym} overall={result.overall} Q={result.Q} "
        f"Q_vis={result.Q_vis} pct_vis={fmt_pct(result.pct_vis)} "
        f"{ms:.1f}ms hash={result.result_hash[:12]}"
    )
    print(line)
    if single:
        reasons = format_non_pass_checks(result.checks)
        if reasons:
            print(f"  reasons: {reasons}")
        integ = result.integrity
        if integ.get("visible_depth_unreliable"):
            print(
                f"  integrity: wall_qty_t0={integ.get('wall_qty_t0')} "
                f"wall_vnd_t0={integ.get('wall_vnd_t0')} "
                f"net_cancelled_qty={integ.get('net_cancelled_qty')} "
                f"net_cancelled_vnd={integ.get('net_cancelled_vnd')}"
            )


def _submit_sim_order(
    conn: Any,
    *,
    result: PretradeResult,
    symbol: str,
    side: Literal["BUY", "SELL"],
    limit_px: Decimal | None,
    rho: float,
    as_of: datetime | None,
    fees: Any,
    portfolio_id: int,
    sim_port: Any,
    mid: Decimal,
    run_id: str,
) -> int:
    """FORMULAS §S1a/§S1b — insert exec.sim_order + create reserves on PASS/WARN."""
    from undercurrent.execution.simulator import buy_reserve_vnd, p_hat_hi
    from undercurrent.store import repositories as repos

    decision_ts = as_of or datetime.now(tz=HCM)
    gate = result.overall
    if gate in ("PASS", "WARN"):
        status = "WORKING"
    else:
        status = "REJECTED"

    reserve_cash = Decimal(0)
    reserve_qty = 0
    if status == "WORKING":
        i_hi = float(result.impact_bps[1])
        if side == "BUY":
            ph = p_hat_hi(mid_dec=mid, side="BUY", i_hi_bps=i_hi)
            reserve_cash = buy_reserve_vnd(
                qty=result.Q, p_hat=ph, fee_rate=float(fees.buy_fee_rate)
            )
        else:
            reserve_qty = int(result.Q)

    # arrival_ts + run_id are NOT NULL in schema — always set
    pretrade_payload = result_to_json(result)
    oid = repos.insert_sim_order(
        conn,
        {
            "portfolio_id": portfolio_id,
            "symbol": symbol,
            "side": side,
            "qty": result.Q,
            "limit_px": limit_px,
            "participation": rho,
            "decision_ts": decision_ts,
            "arrival_ts": decision_ts,
            "status": status,
            "pretrade": json.dumps(pretrade_payload),
            "tca": None,
            "run_id": run_id,
            "research_mode": False,
            "gate_overall": gate,
            "reserve_cash_vnd": reserve_cash if status == "WORKING" else None,
            "reserve_qty": reserve_qty if status == "WORKING" else None,
        },
    )
    if status == "WORKING" and sim_port is not None:
        if side == "BUY" and reserve_cash > 0:
            sim_port.reserve_buy(oid, reserve_cash)
        elif side == "SELL" and reserve_qty > 0:
            sim_port.reserve_sell(oid, symbol, reserve_qty)
    return oid


def _summary(overalls: list[str], times_ms: list[float]) -> None:
    counts = Counter(overalls)
    parts = [f"{k}={counts[k]}" for k in ("PASS", "WARN", "REJECT") if counts.get(k)]
    if not times_ms:
        print("summary: " + ", ".join(parts))
        return
    s = sorted(times_ms)
    p50 = statistics.median(s)
    # nearest-rank p95
    idx = min(len(s) - 1, max(0, int(round(0.95 * (len(s) - 1)))))
    p95 = s[idx]
    print(
        f"summary: n={len(s)} overall[{', '.join(parts)}] "
        f"ms p50={p50:.1f} p95={p95:.1f} max={max(s):.1f}"
    )


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="undercurrent-pretrade")
    p.add_argument("--date", required=True, help="Session date YYYY-MM-DD (HCM)")
    p.add_argument("--symbol", default=None)
    p.add_argument("--side", default="BUY", choices=["BUY", "SELL", "buy", "sell"])
    p.add_argument("--notional", type=str, default=None)
    p.add_argument("--quantity", type=int, default=None)
    p.add_argument("--limit", type=str, default=None)
    p.add_argument("--rho", type=float, default=None)
    p.add_argument("--as-of", dest="as_of", default=None)
    p.add_argument("--record", action="store_true")
    p.add_argument(
        "--submit",
        action="store_true",
        help="F007: record audit + insert exec.sim_order (WORKING/REJECTED + reserves)",
    )
    p.add_argument("--portfolio", type=str, default=None)
    p.add_argument("--json", action="store_true")
    p.add_argument("--limits", type=str, default=None)
    p.add_argument("--fees", type=str, default=None)
    p.add_argument("--bronze-root", default="bronze")
    p.add_argument(
        "--out-dir",
        default="reports/pretrade",
        help="Batch report directory (md+json); unused for single-symbol",
    )
    args = p.parse_args(argv)

    # ---- one-time setup (excluded from per-call latency) ----
    t_setup0 = time.perf_counter()
    limits_p, fees_p, port_p = default_paths()
    if args.limits:
        limits_p = Path(args.limits)
    if args.fees:
        fees_p = Path(args.fees)
    if args.portfolio:
        port_p = Path(args.portfolio)

    try:
        limits = load_limits(limits_p)
        fees = load_fees(fees_p)
        # Placeholder — ledger / YAML resolved after DB probe below
        port = None
        if port_p.name != "portfolio_init.yaml":
            port = YamlDemoPortfolioProvider(port_p).get()
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 3

    notional = Decimal(args.notional) if args.notional else None
    quantity = args.quantity
    limit_px = Decimal(args.limit) if args.limit else None
    as_of = _parse_as_of(args.as_of)
    side_u: Literal["BUY", "SELL"] = "BUY" if args.side.upper() == "BUY" else "SELL"
    session_d = date.fromisoformat(args.date)
    eng_cfg_hash = active_engine_config_hash()

    use_db = True
    engine = None
    try:
        from undercurrent.store.db import make_engine

        engine = make_engine()
        from sqlalchemy import text as sa_text

        with engine.connect() as conn:
            conn.execute(sa_text("SELECT 1"))
    except Exception:
        use_db = False
        engine = None

    if args.submit and not args.symbol:
        print("--submit requires --symbol", file=sys.stderr)
        return 2
    if args.submit and not use_db:
        print("--submit requires database", file=sys.stderr)
        return 3

    sim_port = None
    portfolio_db_id: int | None = None
    portfolio_code = "none"
    submit_run_id = f"CLI-SUBMIT-{args.date}"
    if port_p.name == "portfolio_init.yaml":
        from undercurrent.risk.portfolio import SimPortfolioProvider
        from undercurrent.risk.portfolio_ledger import load_provider_for_session

        if use_db and engine is not None:
            try:
                from undercurrent.store import repositories as repos

                with engine.begin() as conn:
                    try:
                        pid_row, portfolio_code = repos.ensure_sim_portfolio(conn, port_p)
                        portfolio_db_id = int(pid_row)
                    except Exception:  # noqa: BLE001
                        portfolio_db_id = None
                    sim_port = load_provider_for_session(
                        conn,
                        session_date=session_d,
                        config_hash=eng_cfg_hash or "",
                        init_path=port_p,
                        portfolio_id=portfolio_db_id,
                        as_of=as_of,
                    )
                    port = sim_port.get()
            except Exception:  # noqa: BLE001
                sim_port = SimPortfolioProvider(port_p)
                sim_port.load()
                port = sim_port.get()
        else:
            sim_port = SimPortfolioProvider(port_p)
            sim_port.load()
            port = sim_port.get()
        if args.submit and sim_port is None:
            sim_port = SimPortfolioProvider(port_p)
            sim_port.load()
            port = sim_port.get()

    if args.symbol:
        symbols = [args.symbol.upper()]
    else:
        symbols = _equities_from_universe(Path(args.bronze_root), args.date)
        if not symbols and use_db:
            # try data_sample / fixture bronze
            for root in (
                Path(args.bronze_root),
                Path("tests/fixtures/neo/bronze_slice_2026-11-16"),
                Path("data_sample"),
            ):
                symbols = _equities_from_universe(root, args.date)
                if symbols:
                    break
        if not symbols:
            print("no equities in _conn universe event", file=sys.stderr)
            return 2

    # Cache history (ADV/σ) once per session for requested symbols only
    hist_cache: dict[str, tuple[Decimal | None, float | None]] = {}
    feed_snap = None
    if use_db and engine is not None:
        from undercurrent.bars.baseline import adv20_vnd, sigma_d
        from undercurrent.execution.book_freshness import load_session_feed_from_db
        from undercurrent.store import repositories as repos

        with engine.begin() as conn:
            if args.submit and port_p.name == "portfolio_init.yaml":
                portfolio_db_id, portfolio_code = repos.ensure_sim_portfolio(conn, port_p)
            for sym in symbols:
                adv_f = adv20_vnd(conn, symbol=sym, asof=session_d)
                sig_f = sigma_d(conn, symbol=sym, asof=session_d)
                hist_cache[sym] = (
                    Decimal(str(adv_f)) if adv_f is not None else None,
                    sig_f,
                )
            # Feed health from silver/ops — never rescan bronze stockInfo
            if as_of is not None:
                feed_snap = load_session_feed_from_db(conn, args.date, as_of, symbols)
    elif as_of is not None:
        # Offline fallback only when DB unavailable
        from undercurrent.execution.book_freshness import load_session_feed

        for root in (
            Path(args.bronze_root),
            Path("bronze"),
            Path("tests/fixtures/neo/bronze_slice_2026-11-16"),
        ):
            if root.is_dir():
                feed_snap = load_session_feed(root, args.date, as_of, symbols)
                if feed_snap.feed_last_recv is not None or feed_snap.last_recv_by_symbol:
                    break

    setup_ms = (time.perf_counter() - t_setup0) * 1000
    print(DISCLAIMER)
    if not args.json:
        print(f"setup={setup_ms:.1f}ms symbols={len(symbols)} (excluded from per-call DoD)")

    ok = 0
    err = 0
    overalls: list[str] = []
    times_ms: list[float] = []
    report_rows: list[dict[str, Any]] = []
    report_data_as_of: str | None = None
    report_cfg: str | None = None
    single = args.symbol is not None

    for sym in symbols:
        try:
            book = None
            integ = IntegrityContext(available=False)
            adv: Decimal | None = None
            sig: float | None = None
            ao = as_of

            # per-call work only
            t0 = time.perf_counter()
            opposite = False
            if use_db and engine is not None:
                from undercurrent.store import repositories as repos

                with engine.connect() as conn:
                    if ao is None:
                        row = repos.fetch_book_as_of(
                            conn,
                            symbol=sym,
                            as_of=datetime(2099, 1, 1, tzinfo=HCM),
                        )
                        ao = (
                            row["exchange_ts"]
                            if row
                            else datetime(
                                session_d.year,
                                session_d.month,
                                session_d.day,
                                14,
                                30,
                                tzinfo=HCM,
                            )
                        )
                    last_r = feed_snap.last_recv_by_symbol.get(sym) if feed_snap else None
                    book = _book_from_db(
                        conn,
                        sym,
                        ao,
                        last_recv_ts=last_r,
                    )
                    integ = load_integrity_context(
                        conn,
                        symbol=sym,
                        side=side_u,
                        as_of=ao,
                        session_date=session_d,
                        config_hash=eng_cfg_hash,
                    )
                    if args.submit:
                        opposite = repos.has_opposite_working(conn, symbol=sym, side=side_u)
                adv, sig = hist_cache.get(sym, (None, None))

            fh = feed_snap.health_for(sym) if feed_snap is not None else None

            adv_shares = (
                float(adv / book.asks[0].px)
                if adv and book and book.asks and book.asks[0].px > 0
                else (
                    float(adv / book.bids[0].px)
                    if adv and book and book.bids and book.bids[0].px > 0
                    else 0.0
                )
            )
            ev = build_ev_profile(
                prior_session_slot_vols={},
                n_prior_sessions=0,
                adv20_shares=adv_shares,
            )
            result = pretrade(
                symbol=sym,
                side=side_u,
                notional_vnd=notional,
                quantity=quantity,
                limit_px=limit_px,
                rho=args.rho,
                as_of=ao,
                book=book,
                adv20_vnd=adv,
                sigma_d=sig,
                ev=ev,
                integrity=integ,
                feed_health=fh,
                portfolio=port,
                limits=limits,
                fees=fees,
                portfolio_id=portfolio_code if args.submit else str(port_p),
                universe=symbols if not single else [sym],
                opposite_working=opposite,
            )
            ms = (time.perf_counter() - t0) * 1000
            times_ms.append(ms)
            overalls.append(result.overall)
            if not single:
                report_rows.append(row_from_result(result, adv20_vnd=adv))
                report_data_as_of = report_data_as_of or result.data_as_of
                report_cfg = report_cfg or result.config_hash

            if args.json:
                print(json.dumps(result_to_json(result), ensure_ascii=False))
            else:
                _print_text(sym, result, ms, single=single)

            if (args.record or args.submit) and use_db and engine is not None:
                from undercurrent.store import repositories as repos

                with engine.begin() as conn:
                    record(
                        result,
                        conn=conn,
                        run_context={
                            "date": args.date,
                            "cli": True,
                            "call_ms": ms,
                            "submit": bool(args.submit),
                        },
                    )
                    if args.submit:
                        if portfolio_db_id is None:
                            raise RuntimeError("portfolio_db_id missing for --submit")
                        repos.ensure_instrument(conn, sym, "HOSE", "EQUITY")
                        mid = Decimal(1)
                        if book is not None and book.bids and book.asks:
                            mid = (book.bids[0].px + book.asks[0].px) / 2
                        oid = _submit_sim_order(
                            conn,
                            result=result,
                            symbol=sym,
                            side=side_u,
                            limit_px=limit_px,
                            rho=args.rho or limits.participation_rate,
                            as_of=ao,
                            fees=fees,
                            portfolio_id=portfolio_db_id,
                            sim_port=sim_port,
                            mid=mid,
                            run_id=submit_run_id,
                        )
                        st = "WORKING" if result.overall in ("PASS", "WARN") else "REJECTED"
                        print(
                            f"sim_order_id={oid} status={st} gate={result.overall} "
                            f"portfolio_id={portfolio_db_id}"
                        )
                        from datetime import date as _date

                        from undercurrent.cycle.runner import dirty_hint_message
                        from undercurrent.ops.audit import write_audit
                        from undercurrent.ops.stage_run import mark_engine_dirty_from

                        d0 = _date.fromisoformat(str(args.date))
                        pretrade_hash = None
                        try:
                            import hashlib

                            pretrade_hash = hashlib.sha256(
                                json.dumps(
                                    result_to_json(result), sort_keys=True, default=str
                                ).encode()
                            ).hexdigest()
                        except Exception:  # noqa: BLE001
                            pretrade_hash = None
                        try:
                            with engine.begin() as dconn:
                                write_audit(
                                    dconn,
                                    action="SIM_ORDER_SUBMIT",
                                    entity="sim_order",
                                    entity_id=str(oid),
                                    after_state={
                                        "order_id": oid,
                                        "gate": result.overall,
                                        "pretrade_hash": pretrade_hash,
                                        "symbol": sym,
                                        "side": side_u,
                                        "session_date": str(args.date),
                                    },
                                )
                                mark_engine_dirty_from(dconn, from_date=d0)
                        except Exception:  # noqa: BLE001
                            pass
                        print(dirty_hint_message(from_date=d0))
            ok += 1
        except PretradeError as e:
            err += 1
            print(json.dumps(e.to_dict(), ensure_ascii=False), file=sys.stderr)
        except Exception as e:  # noqa: BLE001
            err += 1
            print(f"error {sym}: {e}", file=sys.stderr)
            return 4

    if not args.json and not single:
        _summary(overalls, times_ms)

    if not single and report_rows:
        payload = build_payload(
            report_rows,
            session_date=args.date,
            side=side_u,
            notional_vnd=notional,
            as_of=as_of,
            data_as_of=report_data_as_of,
            config_hash=report_cfg,
        )
        stem = report_stem(
            session_date=args.date,
            as_of=as_of,
            side=side_u,
            notional_vnd=notional,
        )
        md_path, json_path = write_report(payload, out_dir=Path(args.out_dir), stem=stem)
        print(f"pretrade_report wrote {md_path} + {json_path.name}")

    if err and ok:
        return 5
    if err and not ok:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
