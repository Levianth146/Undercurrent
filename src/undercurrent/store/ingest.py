"""CLI: bronze → decode → map → DQ → silver upsert."""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from undercurrent.dq.checks.core import (
    check_duplicate_payload,
    check_stale_regress,
    effective_phase,
    finalize_duplicate_issues,
    update_market_session,
)
from undercurrent.dq.state import IngestState
from undercurrent.dq.types import Issue
from undercurrent.providers.neo.decode import DecodeFailure, DecodeSuccess, decode_frame
from undercurrent.providers.neo.mapper import (
    extract_open_interest,
    is_futures_symbol,
    map_market_info,
    map_stock_info_foreign,
    map_stock_info_future,
    map_stock_info_quote,
    payload_hash,
)
from undercurrent.providers.ssi.mapper import map_equity_daily, map_index_daily
from undercurrent.store.bronze_reader import BronzeRecord, load_bronze_sorted
from undercurrent.store.db import make_engine
from undercurrent.store.repositories import (
    ensure_instrument,
    insert_foreign,
    insert_futures,
    insert_index,
    insert_issues,
    insert_quotes,
    upsert_daily_bars,
)


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="undercurrent-ingest")
    p.add_argument("--date", required=True, help="YYYY-MM-DD session date")
    p.add_argument("--bronze-root", default=None)
    p.add_argument("--provider", default="all", choices=["neo", "ssi", "all", "NEO", "SSI"])
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--run-id", default=None)
    return p.parse_args(argv)


def run_ingest(
    *,
    session_date: str,
    bronze_root: Path,
    provider: str = "all",
    dry_run: bool = False,
    run_id: str | None = None,
) -> tuple[int, IngestState, list[Issue]]:
    run_id = run_id or f"INGEST-{session_date}-{datetime.now(UTC).strftime('%Y%m%d%H%M%S')}"
    try:
        records = load_bronze_sorted(bronze_root, session_date, provider=provider)
    except FileNotFoundError:
        return 3, IngestState(), []
    if not records and not list(bronze_root.rglob("*.jsonl*")):
        return 3, IngestState(), []

    state = IngestState()
    issues: list[Issue] = []
    quotes: list[Any] = []
    foreigns: list[Any] = []
    indexes: list[Any] = []
    futures: list[Any] = []
    daily: list[Any] = []
    d = date.fromisoformat(session_date)

    for rec in records:
        state.note_frame()
        if rec.provider.upper() == "SSI":
            _handle_ssi(rec, daily, issues, d)
            continue
        if isinstance(rec.payload, (bytes, bytearray)):
            _handle_neo_bin(rec, state, issues, quotes, foreigns, indexes, futures, d)
        elif isinstance(rec.payload, dict) and (
            "rest" in rec.topic.lower() or rec.topic == "rest_snapshot"
        ):
            _handle_rest(rec, state)
        elif isinstance(rec.payload, dict) and "trading_date" in rec.payload:
            _handle_ssi(rec, daily, issues, d)

    issues.extend(finalize_duplicate_issues(state, session_date=d))

    if dry_run:
        return 0, state, issues

    engine = make_engine()
    with engine.begin() as conn:
        for q in quotes:
            ensure_instrument(conn, q.symbol, "HOSE", "EQUITY")
        for f in futures:
            ensure_instrument(conn, f.symbol, "HNX_DERIV", "FUTURE")
        for ix in indexes:
            ensure_instrument(conn, ix.symbol, "INDEX", "INDEX")
        for b in daily:
            ensure_instrument(
                conn,
                b.symbol,
                "INDEX" if b.open_px is None and b.high_px is None else "HOSE",
                "INDEX" if b.open_px is None and b.high_px is None else "EQUITY",
            )
        n = 0
        n += insert_quotes(conn, quotes)
        n += insert_foreign(conn, foreigns)
        n += insert_index(conn, indexes)
        n += insert_futures(conn, futures)
        n += upsert_daily_bars(conn, daily)
        state.silver_written = n
        insert_issues(conn, issues, run_id=run_id)
    return 0, state, issues


def _handle_rest(rec: BronzeRecord, state: IngestState) -> None:
    body = rec.payload
    if not isinstance(body, dict):
        return
    # unwrap common envelopes
    inner = body.get("data")
    data: dict[str, Any] = inner if isinstance(inner, dict) else body
    sym = str(data.get("symbol") or data.get("code") or rec.key or "")
    oi = extract_open_interest(data)
    if sym and oi is not None:
        state.set_oi(sym, rec.recv_ts, oi)


def _handle_ssi(rec: BronzeRecord, daily: list[Any], issues: list[Issue], d: date) -> None:
    payload = rec.payload
    if not isinstance(payload, dict):
        return
    rows = payload.get("data") if isinstance(payload.get("data"), list) else None
    if rows is None:
        rows = [payload]
    for row in rows:
        if not isinstance(row, dict) or "trading_date" not in row:
            continue
        if "index_value" in row or (
            str(row.get("symbol", "")).upper() in {"VN30", "VNINDEX", "HNXINDEX"}
        ):
            daily.append(map_index_daily(row))
        else:
            daily.append(map_equity_daily(row))


def _handle_neo_bin(
    rec: BronzeRecord,
    state: IngestState,
    issues: list[Issue],
    quotes: list[Any],
    foreigns: list[Any],
    indexes: list[Any],
    futures: list[Any],
    d: date,
) -> None:
    raw = bytes(rec.payload)
    result = decode_frame(raw)
    if isinstance(result, DecodeFailure):
        state.malformed_decode += 1
        issues.append(
            Issue(
                issue_type="MALFORMED",
                severity="ERROR",
                session_date=d,
                provider="NEO",
                data_ts=rec.recv_ts,
                details={
                    "error": result.error,
                    "field": result.field,
                    "branch": result.branch,
                    "bronze_file": str(rec.path),
                    "seq": rec.seq,
                },
            )
        )
        return
    assert isinstance(result, DecodeSuccess)
    topic = result.topic
    fields = result.fields
    bronze_ref = f"{rec.path.name}:{rec.seq}"

    if topic == "marketSession":
        market = str(fields.get("marketCode") or fields.get("rawMarketCode") or "HOSE")
        status = str(fields.get("marketStatus") or fields.get("rawMarketStatus") or "")
        issues.extend(
            update_market_session(market=market, status=status, ts=rec.recv_ts, state=state)
        )
        return

    if topic == "marketInfo":
        # indexTime is clock-of-day only; use recv_ts as exchange_ts with EXCHANGE
        # when indexTime present (latency still not computable without full ISO).
        has_ex = bool(fields.get("indexTime"))
        indexes.append(
            map_market_info(
                fields,
                recv_ts=rec.recv_ts,
                raw=raw,
                bronze_ref=bronze_ref,
                exchange_ts=rec.recv_ts if has_ex else None,
            )
        )
        return

    if topic != "stockInfo":
        return

    symbol = str(fields.get("symbol") or "")
    ph = payload_hash(raw)
    if check_duplicate_payload(symbol=symbol, payload_hash=ph, state=state):
        return

    cum = fields.get("totalTradingVolume")
    cum_i = int(cum) if cum is not None else None
    regress = check_stale_regress(
        symbol=symbol,
        session_date=d,
        cum_vol=cum_i,
        bronze_file=str(rec.path),
        seq=rec.seq,
        state=state,
        data_ts=rec.recv_ts,
    )
    issues.extend(regress)
    if regress:
        return

    market = "FU" if is_futures_symbol(symbol) else "HOSE"
    phase = effective_phase(market=market, ts=rec.recv_ts, state=state)

    if is_futures_symbol(symbol):
        oi = state.asof_oi(symbol, rec.recv_ts)
        futures.append(
            map_stock_info_future(
                fields, recv_ts=rec.recv_ts, raw=raw, bronze_ref=bronze_ref, open_interest=oi
            )
        )
    else:
        quotes.append(
            map_stock_info_quote(
                fields, recv_ts=rec.recv_ts, raw=raw, bronze_ref=bronze_ref, phase=phase
            )
        )
        foreigns.append(
            map_stock_info_foreign(fields, recv_ts=rec.recv_ts, raw=raw, bronze_ref=bronze_ref)
        )


def main(argv: list[str] | None = None) -> None:
    args = _parse_args(argv)
    from undercurrent.common.settings import get_settings

    root = Path(args.bronze_root) if args.bronze_root else Path(get_settings().bronze_dir)
    if not root.exists():
        print(f"bronze missing: {root}", file=sys.stderr)
        raise SystemExit(3)
    code, state, issues = run_ingest(
        session_date=args.date,
        bronze_root=root,
        provider=args.provider,
        dry_run=args.dry_run,
        run_id=args.run_id,
    )
    print(
        f"ingest done code={code} frames={state.frames_seen} "
        f"malformed={state.malformed_decode} regress={state.stale_regress} "
        f"suppressed={state.suppressed_identical} issues={len(issues)}"
    )
    raise SystemExit(code)


if __name__ == "__main__":
    main()
