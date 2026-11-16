"""F003 engine CLI — REPLAY/LIVE Source → pipeline → bars → audit."""

from __future__ import annotations

import argparse
import asyncio
import sys
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import yaml

from undercurrent.bars.builder import BarBuilder, BarRow
from undercurrent.bars.grid import resolve_universe
from undercurrent.common.clock import EventClock
from undercurrent.common.settings import get_settings
from undercurrent.engine.run_id import bars_hash, config_hash, git_sha, make_run_id
from undercurrent.engine.state import live_running_for_date, upsert_engine_state
from undercurrent.store.bronze_reader import iter_bronze_merged
from undercurrent.store.db import make_engine
from undercurrent.store.pipeline import run_pipeline
from undercurrent.store.repositories import append_engine_run_audit, replace_bars_for_config


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="undercurrent-engine")
    p.add_argument("--date", required=True, help="YYYY-MM-DD")
    p.add_argument("--mode", default="REPLAY", choices=["REPLAY", "LIVE"])
    p.add_argument("--speed", type=int, default=0, choices=[0, 1, 10])
    p.add_argument("--bronze-root", default=None)
    p.add_argument("--bars", default=True, action=argparse.BooleanOptionalAction)
    p.add_argument("--config", default=None)
    p.add_argument("--dry-run", action="store_true")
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


async def _pace_sleep(prev: datetime | None, ts: datetime, *, speed: int) -> None:
    if speed <= 0 or prev is None:
        return
    delta = (ts - prev).total_seconds()
    if delta > 0:
        await asyncio.sleep(delta / float(speed))


def run_engine(args: argparse.Namespace) -> int:
    settings = get_settings()
    root = Path(args.bronze_root) if args.bronze_root else Path(settings.bronze_dir)
    if not root.exists():
        print(f"bronze missing: {root}", file=sys.stderr)
        return 3

    cfg_path = Path(args.config) if args.config else Path(settings.analytics_config)
    mr_path = Path(settings.market_rules_config)
    analytics = _load_analytics(cfg_path)
    bars_cfg = analytics.get("bars") or {}
    bar_seconds = list(bars_cfg.get("seconds") or [15, 60])
    feed_gap_sec = int(bars_cfg.get("feed_gap_sec") or settings.stall_threshold_sec)
    extra = list(analytics.get("extra_equities") or [])

    gsha = git_sha()
    chash = config_hash(cfg_path, mr_path)
    run_id = make_run_id(mode=args.mode, session_date=args.date, git=gsha, cfg_hash=chash)
    d = date.fromisoformat(args.date)

    _, universe_src = resolve_universe(
        conn_universe=None, inferred_symbols=set(), extra_equities=extra
    )

    builder = BarBuilder(
        session_date=d,
        universe=[],
        bar_seconds=bar_seconds,
        feed_gap_sec=feed_gap_sec,
        market="HOSE",
    )
    clock = EventClock()
    last_ts: datetime | None = None

    def on_accepted(**kwargs: Any) -> None:
        nonlocal last_ts
        quotes = kwargs.get("quotes") or []
        futures = kwargs.get("futures") or []
        if quotes:
            q = quotes[-1]
            builder.ensure_symbol(q.symbol)
            phase_cont = str(q.phase).upper().startswith("CONT") or q.phase in {
                "CONT_AM",
                "CONT_PM",
                "LO",
            }
            builder.on_quote(
                symbol=q.symbol,
                ts=q.recv_ts,
                cum_vol=q.cum_vol,
                cum_val=_dec(q.cum_val),
                f_buy_vol=None,
                f_sell_vol=None,
                last_px=_dec(q.last_px),
                quote=q,
                phase_cont=phase_cont,
            )
            last_ts = q.recv_ts
        if futures:
            f = futures[-1]
            builder.ensure_symbol(f.symbol)
            builder.on_quote(
                symbol=f.symbol,
                ts=f.recv_ts,
                cum_vol=getattr(f, "cum_vol", None),
                cum_val=_dec(getattr(f, "cum_val", None)),
                f_buy_vol=None,
                f_sell_vol=None,
                last_px=_dec(getattr(f, "last_px", None)),
                quote=f,
                open_interest=getattr(f, "open_interest", None),
                phase_cont=True,
            )
            last_ts = f.recv_ts

    records = list(iter_bronze_merged(root, args.date, provider="NEO"))

    # SPEED pacing: sleep on event-time deltas only (outputs unchanged)
    if args.mode == "REPLAY" and args.speed > 0:

        async def _pace_all() -> None:
            prev: datetime | None = None
            for rec in records:
                await _pace_sleep(prev, rec.recv_ts, speed=args.speed)
                prev = rec.recv_ts

        asyncio.run(_pace_all())

    for rec in records:
        try:
            clock.advance(rec.recv_ts)
        except ValueError:
            pass

    code, state, _issues = run_pipeline(
        session_date=args.date,
        bronze_root=root,
        provider="NEO",
        dry_run=args.dry_run,
        run_id=run_id,
        bars_enabled=bool(args.bars),
        records=iter(records),
        on_accepted=on_accepted if args.bars else None,
    )
    if code != 0:
        return code

    if not args.bars:
        print(f"engine mode={args.mode} run_id={run_id} bars=off frames={state.frames_seen}")
        return 0

    final_ts = last_ts or clock.now or (records[-1].recv_ts if records else None)
    if final_ts is not None:
        builder.finish(final_ts)

    if builder.universe:
        universe_src = "INFERRED"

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

    print(
        f"engine mode={args.mode} run_id={run_id} clock={clock.now} "
        f"bars={len(ordered)} bars_hash={bhash} universe={universe_src}"
    )

    if args.dry_run:
        print(f"dry-run bars_hash={bhash}")
        return 0

    eng = make_engine()
    try:
        with eng.begin() as conn:
            if args.mode == "REPLAY" and live_running_for_date(conn, args.date):
                print("refused: LIVE run active for date", file=sys.stderr)
                return 5
            replace_bars_for_config(conn, session_date=d, config_hash=chash, rows=dicts)
            upsert_engine_state(
                conn,
                run_id=run_id,
                mode=args.mode,
                clock_ts=clock.now,
                status="COMPLETE",
                details={
                    "session_date": args.date,
                    "config_hash": chash,
                    "speed": args.speed,
                    "universe_source": universe_src,
                    "UNIVERSE_INFERRED": universe_src == "INFERRED",
                },
            )
            append_engine_run_audit(
                conn,
                session_date=args.date,
                after_state={
                    "run_id": run_id,
                    "mode": args.mode,
                    "session_date": args.date,
                    "config_hash": chash,
                    "git_sha": gsha,
                    "bars_count": len(ordered),
                    "bars_hash": bhash,
                },
            )
    except Exception as exc:  # noqa: BLE001
        print(f"db failure: {exc}", file=sys.stderr)
        return 4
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
