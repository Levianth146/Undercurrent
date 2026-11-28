"""Shared accept/map/DQ/silver (+ optional bars) pipeline — F002 ingest + F003 engine."""

from __future__ import annotations

import resource
import time
from collections.abc import Callable, Iterator, Mapping
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import structlog

from undercurrent.collector.ssi_rebase import RebaseGate, read_markers
from undercurrent.common.profile import StageTimer
from undercurrent.dq.checks.core import (
    auction_string_issue,
    check_duplicate_payload,
    check_stale_regress,
    effective_phase,
    finalize_duplicate_issues,
    finalize_malformed_issues,
    finalize_phase_mismatch_issues,
    finalize_pipeline_stats_issue,
    finalize_stale_regress_issues,
    finalize_unsupported_topic_issues,
    update_market_session,
)
from undercurrent.dq.corporate_action import (
    CloseChange,
    Rebase,
    corporate_action_issues,
    detect_rebases,
    load_thresholds,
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
_log = structlog.get_logger(__name__)

# Optional bar builder hook: (rec, state) -> None; flush via on_flush/on_complete
BarHandler = Callable[..., None]


def _rss_mb() -> float:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0


def _flush(
    conn: Any,
    *,
    quotes: list[Any],
    foreigns: list[Any],
    indexes: list[Any],
    futures: list[Any],
    daily: list[Any],
    state: IngestState,
    profile: StageTimer | None = None,
    close_changes: list[CloseChange] | None = None,
) -> None:
    def _timed(name: str, fn: Callable[[], int] | Callable[[], None]) -> int:
        if profile is None:
            out = fn()
            return int(out or 0)
        t0 = time.perf_counter()
        out = fn()
        profile.add(name, time.perf_counter() - t0)
        return int(out or 0)

    # One ensure_instrument per distinct symbol — per-row calls dominated day-19 db_write (~6 min).
    def _ensure_all() -> None:
        for sym in {q.symbol for q in quotes}:
            ensure_instrument(conn, sym, "HOSE", "EQUITY")
        for sym in {f.symbol for f in futures}:
            ensure_instrument(conn, sym, "HNX_DERIV", "FUTURE")
        for sym in {ix.symbol for ix in indexes}:
            ensure_instrument(conn, sym, "INDEX", "INDEX")
        seen_daily: set[str] = set()
        for b in daily:
            if b.symbol in seen_daily:
                continue
            seen_daily.add(b.symbol)
            ensure_instrument(
                conn,
                b.symbol,
                "INDEX" if b.open_px is None and b.high_px is None else "HOSE",
                "INDEX" if b.open_px is None and b.high_px is None else "EQUITY",
            )

    _timed("db_write_ensure", _ensure_all)
    n = 0

    n += _timed("db_write_quotes", lambda: insert_quotes(conn, quotes))
    n += _timed("db_write_foreign", lambda: insert_foreign(conn, foreigns))
    n += _timed("db_write_index", lambda: insert_index(conn, indexes))
    n += _timed("db_write_futures", lambda: insert_futures(conn, futures))
    n += _timed(
        "db_write_daily",
        lambda: upsert_daily_bars(conn, daily, changes=close_changes),
    )
    state.silver_written += n
    quotes.clear()
    foreigns.clear()
    indexes.clear()
    futures.clear()
    daily.clear()


def _warn_close_corrections(changes: list[CloseChange], rebases: list[Rebase]) -> None:
    """Log rewritten SSI closes that belong to no rebase (ordinary corrections)."""
    rebased = {(r.symbol, d) for r in rebases for d in r.dates}
    for c in changes:
        if (c.symbol, c.session_date) not in rebased:
            _log.warning(
                "ssi_close_corrected",
                symbol=c.symbol,
                bar_date=c.session_date.isoformat(),
                old_close=str(c.old_close),
                new_close=str(c.new_close),
            )


def _handle_ssi(
    rec: BronzeRecord,
    daily: list[Any],
    gate: RebaseGate | None = None,
    refused: dict[str, Mapping[str, Any]] | None = None,
) -> None:
    """Map SSI daily rows, skipping those ``gate`` refuses (open rebase marker).

    ``refused`` collects symbol → the marker that was open when the row was fetched.
    """
    payload = rec.payload
    if not isinstance(payload, dict):
        return
    rows = payload.get("data") if isinstance(payload.get("data"), list) else None
    if rows is None:
        rows = [payload]
    for row in rows:
        if not isinstance(row, dict) or "trading_date" not in row:
            continue
        symbol = str(row.get("symbol", "")).upper()
        if gate is not None and gate.refuses(rec.conn_id or "", symbol, rec.recv_ts):
            opened = gate.open_marker(symbol, rec.recv_ts)
            if refused is not None and opened is not None:
                refused[symbol] = opened
            continue
        if "index_value" in row or (
            str(row.get("symbol", "")).upper() in {"VN30", "VNINDEX", "HNXINDEX"}
        ):
            bar = map_index_daily(row)
        else:
            bar = map_equity_daily(row)
        daily.append(bar.model_copy(update={"fetched_at": rec.recv_ts}))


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
        # Aggregated at finalize (natural-key upsert); keep last sample in state.
        state.last_malformed = {
            "error": result.error,
            "field": result.field,
            "branch": result.branch,
            "bronze_file": str(rec.path),
            "seq": rec.seq,
        }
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
        # Same-frame foreign for futures (foreignBuyVolume / foreignSellVolume)
        foreigns.append(
            map_stock_info_foreign(fields, recv_ts=rec.recv_ts, raw=raw, bronze_ref=bronze_ref)
        )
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


def run_pipeline(
    *,
    session_date: str,
    bronze_root: Path,
    provider: str = "all",
    dry_run: bool = False,
    run_id: str | None = None,
    bars_enabled: bool = False,
    records: Iterator[BronzeRecord] | None = None,
    on_accepted: BarHandler | None = None,
    cache_writer: Any | None = None,
    profile: StageTimer | None = None,
) -> tuple[int, IngestState, list[Issue]]:
    """Shared silver pipeline. ``bars_enabled`` reserves the bar path (US2+).

    When ``cache_writer`` is set (AcceptedCacheWriter), accepted NEO frames are
    teed into the parquet cache in the same decode pass — no second bronze walk.
    """
    _ = bars_enabled  # wired in US2 bar builder tasks
    timer = profile or StageTimer(enabled=False)
    run_id = run_id or f"INGEST-{session_date}-{datetime.now(UTC).strftime('%Y%m%d%H%M%S')}"
    paths = iter_bronze_files(bronze_root, session_date, provider)
    if records is None and not paths and not list(bronze_root.rglob("*.jsonl*")):
        return 3, IngestState(), []

    state = IngestState()
    issues: list[Issue] = []
    quotes: list[Any] = []
    foreigns: list[Any] = []
    indexes: list[Any] = []
    futures: list[Any] = []
    daily: list[Any] = []
    d = date.fromisoformat(session_date)
    rebase_markers = read_markers(bronze_root, session_date)
    gate = RebaseGate(read_markers(bronze_root))
    refused: dict[str, Mapping[str, Any]] = {}
    close_changes: list[CloseChange] = []

    engine = None if dry_run else make_engine()
    conn_cm = engine.begin() if engine is not None else None
    conn = conn_cm.__enter__() if conn_cm is not None else None

    stream = records if records is not None else iter_bronze_merged(
        bronze_root, session_date, provider=provider
    )

    try:
        for rec in stream:
            t_bronze = time.perf_counter()
            # bronze_read attributed per-record when stream yields (merge cost)
            timer.add("bronze_read", time.perf_counter() - t_bronze)
            state.note_frame()
            state.peak_rss_mb = max(state.peak_rss_mb or 0.0, _rss_mb())
            if rec.provider.upper() == "SSI":
                _handle_ssi(rec, daily, gate, refused)
            elif isinstance(rec.payload, (bytes, bytearray)):
                before_q = len(quotes)
                before_fo = len(foreigns)
                before_fu = len(futures)
                t0 = time.perf_counter()
                _handle_neo_bin(rec, state, issues, quotes, foreigns, indexes, futures, d)
                timer.add("decode", time.perf_counter() - t0)
                accepted = len(quotes) > before_q or len(futures) > before_fu
                if accepted:
                    timer.add("accept", 0.0)  # accept work is inside decode/map
                if accepted and (on_accepted is not None or cache_writer is not None):
                    quote = quotes[-1] if len(quotes) > before_q else None
                    foreign = foreigns[-1] if len(foreigns) > before_fo else None
                    future = futures[-1] if len(futures) > before_fu else None
                    phase = None
                    if quote is not None:
                        phase = getattr(quote, "phase", None)
                    elif future is not None:
                        # Futures phase from FU marketSession as-of (same as mapper path)
                        phase = effective_phase(
                            market="FU", ts=rec.recv_ts, state=state
                        )
                    t1 = time.perf_counter()
                    if on_accepted is not None:
                        on_accepted(
                            rec=rec,
                            state=state,
                            quote=quote,
                            foreign=foreign,
                            future=future,
                            phase=phase,
                        )
                    if cache_writer is not None:
                        from undercurrent.store.accepted_cache import (
                            accepted_frame_dict_from_snapshots,
                        )

                        cache_writer.write_frame(
                            accepted_frame_dict_from_snapshots(
                                rec=rec,
                                quote=quote,
                                foreign=foreign,
                                future=future,
                            )
                        )
                    timer.add("accept", time.perf_counter() - t1)
            elif isinstance(rec.payload, dict) and (
                "rest" in rec.topic.lower() or rec.topic == "rest_snapshot"
            ):
                if is_futures_oi_snapshot(rec.payload):
                    apply_rest_snapshot_oi(rec.payload, recv_ts=rec.recv_ts, state=state)
            elif isinstance(rec.payload, dict) and "trading_date" in rec.payload:
                _handle_ssi(rec, daily, gate, refused)

            pending = len(quotes) + len(foreigns) + len(indexes) + len(futures) + len(daily)
            if pending >= BATCH_SIZE:
                if conn is not None:
                    t2 = time.perf_counter()
                    _flush(
                        conn,
                        quotes=quotes,
                        foreigns=foreigns,
                        indexes=indexes,
                        futures=futures,
                        daily=daily,
                        state=state,
                        profile=timer,
                        close_changes=close_changes,
                    )
                    timer.add("db_write", time.perf_counter() - t2)
                else:
                    state.silver_written += pending
                    quotes.clear()
                    foreigns.clear()
                    indexes.clear()
                    futures.clear()
                    daily.clear()

        issues.extend(finalize_duplicate_issues(state, session_date=d))
        issues.extend(finalize_stale_regress_issues(state, session_date=d))
        issues.extend(finalize_unsupported_topic_issues(state, session_date=d))
        issues.extend(finalize_malformed_issues(state, session_date=d))
        issues.extend(finalize_phase_mismatch_issues(state))
        issues.extend(finalize_pipeline_stats_issue(state, session_date=d))

        pending = len(quotes) + len(foreigns) + len(indexes) + len(futures) + len(daily)
        if conn is not None:
            t2 = time.perf_counter()
            _flush(
                conn,
                quotes=quotes,
                foreigns=foreigns,
                indexes=indexes,
                futures=futures,
                daily=daily,
                state=state,
                profile=timer,
                close_changes=close_changes,
            )
            rebases = detect_rebases(close_changes, load_thresholds())
            _warn_close_corrections(close_changes, rebases)
            issues.extend(
                corporate_action_issues(
                    session_date=d,
                    markers=rebase_markers,
                    observed=rebases,
                    refused=refused,
                )
            )
            insert_issues(conn, issues, run_id=run_id)
            timer.add("db_write", time.perf_counter() - t2)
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
    timer.note_frames(state.frames_seen)
    timer.peak_rss_mb = max(timer.peak_rss_mb, state.peak_rss_mb or 0.0)
    return 0, state, issues
