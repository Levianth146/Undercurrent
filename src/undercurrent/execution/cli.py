"""CLI: undercurrent-pretrade — FORMULAS §C / contracts/cli.md."""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from undercurrent.execution.impact import BookLevel, build_ev_profile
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


def _result_json(r: PretradeResult) -> dict[str, Any]:
    return {
        "Q": r.Q,
        "Q_vis": r.Q_vis,
        "pct_vis": r.pct_vis,
        "VWAP_vis": str(r.VWAP_vis) if r.VWAP_vis is not None else None,
        "cost_vis_bps": r.cost_vis_bps,
        "impact_bps": list(r.impact_bps),
        "cost_vnd": [str(r.cost_vnd[0]), str(r.cost_vnd[1])],
        "minutes": r.minutes,
        "days": r.days,
        "flags": r.flags,
        "checks": [
            {
                "name": c.name,
                "severity": c.severity,
                "measured": c.measured,
                "threshold": c.threshold,
                "reason": c.reason,
            }
            for c in r.checks
        ],
        "overall": r.overall,
        "inputs_echo": r.inputs_echo,
        "data_as_of": r.data_as_of,
        "source": r.source,
        "history_source": r.history_source,
        "integrity": r.integrity,
        "result_hash": r.result_hash,
        "config_hash": r.config_hash,
    }


def _synthetic_book_from_db(conn: Any, symbol: str, as_of: datetime) -> BookSnapshot | None:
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
    return BookSnapshot(
        exchange_ts=row["exchange_ts"],
        recv_ts=row["recv_ts"],
        phase=str(row["phase"]),
        bids=bids,
        asks=asks,
        ceil_px=ceil,
        floor_px=floor,
        bronze_ref=row.get("bronze_ref"),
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
    p.add_argument("--portfolio", type=str, default=None)
    p.add_argument("--json", action="store_true")
    p.add_argument("--limits", type=str, default=None)
    p.add_argument("--fees", type=str, default=None)
    args = p.parse_args(argv)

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
        port = YamlDemoPortfolioProvider(port_p).get()
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 3

    notional = Decimal(args.notional) if args.notional else None
    quantity = args.quantity
    limit_px = Decimal(args.limit) if args.limit else None
    as_of = _parse_as_of(args.as_of)
    side = args.side.upper()

    # Fixture-friendly path without DB: pure synthetic when --symbol and no DB needed
    # For batch DoD with DB:
    symbols = [args.symbol.upper()] if args.symbol else []
    use_db = True
    engine = None
    try:
        from undercurrent.store.db import make_engine

        engine = make_engine()
    except Exception:
        use_db = False

    if not symbols and use_db and engine is not None:
        from undercurrent.bars.grid import read_conn_universe

        root = Path("bronze")
        detail = read_conn_universe(root, args.date)
        symbols = [s for s in (detail or []) if not str(s).startswith("VN30F")]
        if not symbols:
            # fallback demo VN30 subset for offline
            symbols = ["VIC", "VNM", "HPG"]
            use_db = False
    elif not symbols:
        symbols = ["VIC", "VNM", "HPG"]
        use_db = False

    ok = 0
    err = 0
    print(DISCLAIMER)
    for sym in symbols:
        t0 = time.perf_counter()
        try:
            book = None
            adv = None
            sig = None
            integ = IntegrityContext()
            if use_db and engine is not None:
                with engine.connect() as conn:
                    ao = as_of or datetime(2026, 11, 16, 13, 0, tzinfo=HCM)
                    book = _synthetic_book_from_db(conn, sym, ao)
                    from datetime import date as date_cls

                    from undercurrent.bars.baseline import adv20_vnd, sigma_d

                    d = date_cls.fromisoformat(args.date)
                    adv_f = adv20_vnd(conn, symbol=sym, asof=d)
                    sig_f = sigma_d(conn, symbol=sym, asof=d)
                    adv = Decimal(str(adv_f)) if adv_f is not None else None
                    sig = sig_f
            # Offline / unit path: require caller fixtures — empty book → DATA_MISSING
            ev = build_ev_profile(
                prior_session_slot_vols={},
                n_prior_sessions=0,
                adv20_shares=float(adv / book.asks[0].px)
                if adv and book and book.asks
                else 0.0,
            )
            result = pretrade(
                symbol=sym,
                side=side if side in ("BUY", "SELL") else "BUY",
                notional_vnd=notional,
                quantity=quantity,
                limit_px=limit_px,
                rho=args.rho,
                as_of=as_of,
                book=book,
                adv20_vnd=adv,
                sigma_d=sig,
                ev=ev,
                integrity=integ,
                portfolio=port,
                limits=limits,
                fees=fees,
                portfolio_id=str(port_p),
                universe=symbols if args.symbol is None else None,
            )
            ms = (time.perf_counter() - t0) * 1000
            if args.json:
                print(json.dumps(_result_json(result), ensure_ascii=False))
            else:
                print(
                    f"{sym} overall={result.overall} Q={result.Q} "
                    f"Q_vis={result.Q_vis} pct_vis={result.pct_vis:.4f} "
                    f"{ms:.1f}ms hash={result.result_hash[:12]}"
                )
            if args.record and use_db and engine is not None:
                with engine.begin() as conn:
                    record(result, conn=conn, run_context={"date": args.date, "cli": True})
            ok += 1
        except PretradeError as e:
            err += 1
            print(json.dumps(e.to_dict(), ensure_ascii=False), file=sys.stderr)
        except Exception as e:  # noqa: BLE001
            err += 1
            print(f"error {sym}: {e}", file=sys.stderr)
            return 4

    if err and ok:
        return 5
    if err and not ok:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
