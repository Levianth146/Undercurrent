"""CLI: bronze → decode → map → DQ → silver upsert (streaming merge)."""

from __future__ import annotations

import argparse
import resource
import sys
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from undercurrent.dq.checks.core import (
    auction_string_issue,
    check_duplicate_payload,
    check_stale_regress,
    effective_phase,
    finalize_duplicate_issues,
    finalize_stale_regress_issues,
    finalize_unsupported_topic_issues,
    update_market_session,
)
from undercurrent.dq.state import IngestState
from undercurrent.dq.types import Issue
from undercurrent.providers.neo.decode import (
    DecodeFailure,
    DecodeSuccess,
    DecodeUnsupported,
    decode_frame,
)
from undercurrent.providers.neo.mapper import (
    apply_rest_snapshot_oi,
    compose_market_info_exchange_ts,
    is_futures_oi_snapshot,
    is_futures_symbol,
    map_market_info,
    map_stock_info_foreign,
    map_stock_info_future,
    map_stock_info_quote,
    payload_hash,
)
from undercurrent.providers.ssi.mapper import map_equity_daily, map_index_daily
from undercurrent.store.bronze_reader import BronzeRecord, iter_bronze_files, iter_bronze_merged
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

BATCH_SIZE = 5000


def _rss_mb() -> float:
    # Linux: ru_maxrss is KB
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="undercurrent-ingest")
    p.add_argument("--date", required=True, help="YYYY-MM-DD session date")
    p.add_argument("--bronze-root", default=None)
    p.add_argument("--provider", default="all", choices=["neo", "ssi", "all", "NEO", "SSI"])
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--run-id", default=None)
    return p.parse_args(argv)


def _flush(
    conn: Any,
    *,
    quotes: list[Any],
    foreigns: list[Any],
    indexes: list[Any],
    futures: list[Any],
    daily: list[Any],
    state: IngestState,
) -> None:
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
    state.silver_written += n
    quotes.clear()
    foreigns.clear()
    indexes.clear()
    futures.clear()
    daily.clear()


def run_ingest(
    *,
    session_date: str,
    bronze_root: Path,
    provider: str = "all",
    dry_run: bool = False,
    run_id: str | None = None,
) -> tuple[int, IngestState, list[Issue]]:
    run_id = run_id or f"INGEST-{session_date}-{datetime.now(UTC).strftime('%Y%m%d%H%M%S')}"
    paths = iter_bronze_files(bronze_root, session_date, provider)
    if not paths and not list(bronze_root.rglob("*.jsonl*")):
        return 3, IngestState(), []

    state = IngestState()
    issues: list[Issue] = []
    quotes: list[Any] = []
    foreigns: list[Any] = []
    indexes: list[Any] = []
    futures: list[Any] = []
    daily: list[Any] = []
    d = date.fromisoformat(session_date)

    engine = None if dry_run else make_engine()
    conn_cm = engine.begin() if engine is not None else None
    conn = conn_cm.__enter__() if conn_cm is not None else None

    try:
        for rec in iter_bronze_merged(bronze_root, session_date, provider=provider):
            state.note_frame()
            state.peak_rss_mb = max(state.peak_rss_mb or 0.0, _rss_mb())
            if rec.provider.upper() == "SSI":
                _handle_ssi(rec, daily)
            elif isinstance(rec.payload, (bytes, bytearray)):
                _handle_neo_bin(rec, state, issues, quotes, foreigns, indexes, futures, d)
            elif isinstance(rec.payload, dict) and (
                "rest" in rec.topic.lower() or rec.topic == "rest_snapshot"
            ):
                if is_futures_oi_snapshot(rec.payload):
                    apply_rest_snapshot_oi(rec.payload, recv_ts=rec.recv_ts, state=state)
            elif isinstance(rec.payload, dict) and "trading_date" in rec.payload:
                _handle_ssi(rec, daily)

            pending = len(quotes) + len(foreigns) + len(indexes) + len(futures) + len(daily)
            if pending >= BATCH_SIZE:
                if conn is not None:
                    _flush(
                        conn,
                        quotes=quotes,
                        foreigns=foreigns,
                        indexes=indexes,
                        futures=futures,
                        daily=daily,
                        state=state,
                    )
                else:
                    # dry-run: drop batch so peak RSS stays bounded
                    state.silver_written += pending
                    quotes.clear()
                    foreigns.clear()
                    indexes.clear()
                    futures.clear()
                    daily.clear()

        issues.extend(finalize_duplicate_issues(state, session_date=d))
        issues.extend(finalize_stale_regress_issues(state, session_date=d))
        issues.extend(finalize_unsupported_topic_issues(state, session_date=d))

        pending = len(quotes) + len(foreigns) + len(indexes) + len(futures) + len(daily)
        if conn is not None:
            _flush(
                conn,
                quotes=quotes,
                foreigns=foreigns,
                indexes=indexes,
                futures=futures,
                daily=daily,
                state=state,
            )
            insert_issues(conn, issues, run_id=run_id)
        elif pending:
            state.silver_written += pending
            quotes.clear()
            foreigns.clear()
            indexes.clear()
            futures.clear()
            daily.clear()
    finally:
        if conn_cm is not None:
            conn_cm.__exit__(None, None, None)

    state.peak_rss_mb = max(state.peak_rss_mb or 0.0, _rss_mb())
    return 0, state, issues


def _handle_ssi(rec: BronzeRecord, daily: list[Any]) -> None:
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
    if isinstance(result, DecodeUnsupported):
        state.note_unsupported(result.topic)
        return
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
        ex_ts, src = compose_market_info_exchange_ts(fields, recv_ts=rec.recv_ts)
        indexes.append(
            map_market_info(
                fields,
                recv_ts=rec.recv_ts,
                raw=raw,
                bronze_ref=bronze_ref,
                exchange_ts=ex_ts,
                ts_source=src,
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
    if check_stale_regress(
        symbol=symbol,
        session_date=d,
        cum_vol=cum_i,
        bronze_file=str(rec.path),
        seq=rec.seq,
        state=state,
        data_ts=rec.recv_ts,
    ):
        return

    market = "FU" if is_futures_symbol(symbol) else "HOSE"
    phase = effective_phase(market=market, ts=rec.recv_ts, state=state)

    if is_futures_symbol(symbol):
        oi = state.asof_oi(symbol, rec.recv_ts)
        fut = map_stock_info_future(
            fields, recv_ts=rec.recv_ts, raw=raw, bronze_ref=bronze_ref, open_interest=oi
        )
        if fut.open_interest is not None:
            state.oi_non_null += 1
        futures.append(fut)
    else:
        quote, auction_events = map_stock_info_quote(
            fields, recv_ts=rec.recv_ts, raw=raw, bronze_ref=bronze_ref, phase=phase
        )
        for field, _code in auction_events:
            iss = auction_string_issue(
                field=field,
                phase=phase,
                ts=rec.recv_ts,
                market=market,
                state=state,
                symbol=symbol,
                session_date=d,
            )
            if iss is None:
                continue
            flag = f"MALFORMED_FIELD:{field}"
            if iss.issue_type == "AUCTION_CARRYOVER":
                quote.quality_flags = [f for f in quote.quality_flags if f != flag]
            elif iss.issue_type == "MALFORMED_FIELD" and flag not in quote.quality_flags:
                quote.quality_flags.append(flag)
            issues.append(iss)
        quotes.append(quote)
        foreigns.append(
            map_stock_info_foreign(fields, recv_ts=rec.recv_ts, raw=raw, bronze_ref=bronze_ref)
        )


def _issue_counts(issues: list[Issue]) -> dict[str, int]:
    out: dict[str, int] = {}
    for i in issues:
        out[i.issue_type] = out.get(i.issue_type, 0) + 1
    return out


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
    counts = _issue_counts(issues)
    print(
        f"ingest done code={code} frames={state.frames_seen} "
        f"malformed={state.malformed_decode} regress={state.stale_regress} "
        f"suppressed={state.suppressed_identical} issues={len(issues)} "
        f"oi_non_null={state.oi_non_null} peak_rss_mb={state.peak_rss_mb!r}"
    )
    print(f"issue_counts={counts}")
    raise SystemExit(code)


if __name__ == "__main__":
    main()
