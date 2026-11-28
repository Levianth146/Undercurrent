"""Batched silver inserts with ON CONFLICT DO NOTHING (FR-015)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

from undercurrent.dq.corporate_action import CloseChange
from undercurrent.dq.types import Issue
from undercurrent.normalize.models import (
    DailyBar,
    ForeignSnapshot,
    FutureSnapshot,
    IndexSnapshot,
    QuoteSnapshot,
)

# ops.dq_issue: unique (session_date, issue_type, coalesce(symbol,''), source)
# — insert_issues upserts so re-ingest replaces details/count.


def insert_quotes(conn: Connection, rows: Sequence[QuoteSnapshot]) -> int:
    if not rows:
        return 0
    from undercurrent.store.copy_insert import insert_quotes_copy
    from undercurrent.store.copy_stats import note_copy_fallback

    try:
        return insert_quotes_copy(conn, rows)
    except Exception as exc:  # noqa: BLE001 — fall back to executemany
        note_copy_fallback("mkt.quote_snapshot", exc)
        sql = text(
            """
            INSERT INTO mkt.quote_snapshot (
              exchange_ts, symbol, provider, recv_ts, session_date, phase, ts_source,
              payload_hash, bronze_ref, last_px, last_vol, cum_vol, cum_val,
              open_px, high_px, low_px, ref_px, ceil_px, floor_px,
              bid_px_1, bid_qty_1, bid_px_2, bid_qty_2, bid_px_3, bid_qty_3,
              ask_px_1, ask_qty_1, ask_px_2, ask_qty_2, ask_px_3, ask_qty_3,
              quality_flags
            ) VALUES (
              :exchange_ts, :symbol, :provider, :recv_ts, :session_date, :phase, :ts_source,
              :payload_hash, :bronze_ref, :last_px, :last_vol, :cum_vol, :cum_val,
              :open_px, :high_px, :low_px, :ref_px, :ceil_px, :floor_px,
              :bid_px_1, :bid_qty_1, :bid_px_2, :bid_qty_2, :bid_px_3, :bid_qty_3,
              :ask_px_1, :ask_qty_1, :ask_px_2, :ask_qty_2, :ask_px_3, :ask_qty_3,
              :quality_flags
            )
            ON CONFLICT (provider, symbol, exchange_ts, payload_hash) DO NOTHING
            """
        )
        payloads = [_quote_params(r) for r in rows]
        result = conn.execute(sql, payloads)
        return result.rowcount or 0


def _quote_params(r: QuoteSnapshot) -> dict[str, Any]:
    return {
        "exchange_ts": r.exchange_ts,
        "symbol": r.symbol,
        "provider": r.provider,
        "recv_ts": r.recv_ts,
        "session_date": r.session_date,
        "phase": r.phase,
        "ts_source": r.ts_source,
        "payload_hash": r.payload_hash,
        "bronze_ref": r.bronze_ref,
        "last_px": r.last_px,
        "last_vol": r.last_vol,
        "cum_vol": r.cum_vol,
        "cum_val": r.cum_val,
        "open_px": r.open_px,
        "high_px": r.high_px,
        "low_px": r.low_px,
        "ref_px": r.ref_px,
        "ceil_px": r.ceil_px,
        "floor_px": r.floor_px,
        "bid_px_1": r.bid_px_1,
        "bid_qty_1": r.bid_qty_1,
        "bid_px_2": r.bid_px_2,
        "bid_qty_2": r.bid_qty_2,
        "bid_px_3": r.bid_px_3,
        "bid_qty_3": r.bid_qty_3,
        "ask_px_1": r.ask_px_1,
        "ask_qty_1": r.ask_qty_1,
        "ask_px_2": r.ask_px_2,
        "ask_qty_2": r.ask_qty_2,
        "ask_px_3": r.ask_px_3,
        "ask_qty_3": r.ask_qty_3,
        "quality_flags": r.quality_flags,
    }


def insert_foreign(conn: Connection, rows: Sequence[ForeignSnapshot]) -> int:
    if not rows:
        return 0
    from undercurrent.store.copy_insert import insert_foreign_copy
    from undercurrent.store.copy_stats import note_copy_fallback

    try:
        return insert_foreign_copy(conn, rows)
    except Exception as exc:  # noqa: BLE001
        note_copy_fallback("flow.foreign_snapshot", exc)
        sql = text(
            """
            INSERT INTO flow.foreign_snapshot (
              exchange_ts, symbol, provider, recv_ts, session_date, ts_source,
              payload_hash, bronze_ref, cum_buy_vol, cum_sell_vol, cum_buy_val, cum_sell_val,
              room_remaining, room_total, quality_flags
            ) VALUES (
              :exchange_ts, :symbol, :provider, :recv_ts, :session_date, :ts_source,
              :payload_hash, :bronze_ref, :cum_buy_vol, :cum_sell_vol, :cum_buy_val, :cum_sell_val,
              :room_remaining, :room_total, :quality_flags
            )
            ON CONFLICT (provider, symbol, exchange_ts, payload_hash) DO NOTHING
            """
        )
        payloads = [
            {
                "exchange_ts": r.exchange_ts,
                "symbol": r.symbol,
                "provider": r.provider,
                "recv_ts": r.recv_ts,
                "session_date": r.session_date,
                "ts_source": r.ts_source,
                "payload_hash": r.payload_hash,
                "bronze_ref": r.bronze_ref,
                "cum_buy_vol": r.cum_buy_vol,
                "cum_sell_vol": r.cum_sell_vol,
                "cum_buy_val": r.cum_buy_val,
                "cum_sell_val": r.cum_sell_val,
                "room_remaining": r.room_remaining,
                "room_total": r.room_total,
                "quality_flags": r.quality_flags,
            }
            for r in rows
        ]
        return conn.execute(sql, payloads).rowcount or 0


def insert_index(conn: Connection, rows: Sequence[IndexSnapshot]) -> int:
    if not rows:
        return 0
    from undercurrent.store.copy_insert import insert_index_copy
    from undercurrent.store.copy_stats import note_copy_fallback

    try:
        return insert_index_copy(conn, rows)
    except Exception as exc:  # noqa: BLE001
        note_copy_fallback("mkt.index_snapshot", exc)
        sql = text(
            """
            INSERT INTO mkt.index_snapshot (
              exchange_ts, symbol, provider, recv_ts, session_date, ts_source,
              payload_hash, bronze_ref, index_value, change_pct, cum_vol, cum_val,
              advances, declines, unchanged, ceilings, floors, session_state, quality_flags
            ) VALUES (
              :exchange_ts, :symbol, :provider, :recv_ts, :session_date, :ts_source,
              :payload_hash, :bronze_ref, :index_value, :change_pct, :cum_vol, :cum_val,
              :advances, :declines, :unchanged, :ceilings, :floors, :session_state, :quality_flags
            )
            ON CONFLICT (provider, symbol, exchange_ts, payload_hash) DO NOTHING
            """
        )
        payloads = [
            {
                "exchange_ts": r.exchange_ts,
                "symbol": r.symbol,
                "provider": r.provider,
                "recv_ts": r.recv_ts,
                "session_date": r.session_date,
                "ts_source": r.ts_source,
                "payload_hash": r.payload_hash,
                "bronze_ref": r.bronze_ref,
                "index_value": r.index_value,
                "change_pct": r.change_pct,
                "cum_vol": r.cum_vol,
                "cum_val": r.cum_val,
                "advances": r.advances,
                "declines": r.declines,
                "unchanged": r.unchanged,
                "ceilings": r.ceilings,
                "floors": r.floors,
                "session_state": r.session_state,
                "quality_flags": r.quality_flags,
            }
            for r in rows
        ]
        return conn.execute(sql, payloads).rowcount or 0


def insert_futures(conn: Connection, rows: Sequence[FutureSnapshot]) -> int:
    if not rows:
        return 0
    from undercurrent.store.copy_insert import insert_futures_copy
    from undercurrent.store.copy_stats import note_copy_fallback

    try:
        return insert_futures_copy(conn, rows)
    except Exception as exc:  # noqa: BLE001
        note_copy_fallback("deriv.future_snapshot", exc)
        sql = text(
            """
            INSERT INTO deriv.future_snapshot (
              exchange_ts, symbol, provider, recv_ts, session_date, ts_source,
              payload_hash, bronze_ref, underlying, last_px, cum_vol, cum_val, open_interest,
              bid_px_1, bid_qty_1, ask_px_1, ask_qty_1, quality_flags
            ) VALUES (
              :exchange_ts, :symbol, :provider, :recv_ts, :session_date, :ts_source,
              :payload_hash, :bronze_ref, :underlying, :last_px, :cum_vol, :cum_val, :open_interest,
              :bid_px_1, :bid_qty_1, :ask_px_1, :ask_qty_1, :quality_flags
            )
            ON CONFLICT (provider, symbol, exchange_ts, payload_hash) DO NOTHING
            """
        )
        return conn.execute(sql, [r.model_dump() for r in rows]).rowcount or 0


def upsert_daily_bars(
    conn: Connection,
    rows: Sequence[DailyBar],
    *,
    changes: list[CloseChange] | None = None,
) -> int:
    """Upsert daily bars; mark engine days dirty only when their SSI inputs change.

    ``fetched_at`` guard: a stored row is only overwritten by a fetch at least as new,
    so re-ingesting an old bronze day cannot restore stale values. Identical newer
    data only advances ``fetched_at``.

    All columns are stored, but only a new row or a changed ``close_px`` / ``volume`` /
    ``value_vnd`` (the columns in ``adv_sigma_window_hash``) can dirty a session, and
    only one whose σ/ADV window holds that bar. Returns the number of rows whose
    content was inserted or changed.

    ``changes`` collects SSI equity rows whose close was rewritten, for
    CORPORATE_ACTION_REBASE detection.
    """
    if not rows:
        return 0
    # ``prior`` reads the pre-statement snapshot; RETURNING compares stored values,
    # i.e. after rounding to the column scale.
    sql = text(
        """
        WITH prior AS (
          SELECT open_px, high_px, low_px, close_px, volume, value_vnd,
                 foreign_buy_val, foreign_sell_val, foreign_net_val, meta
          FROM ref.daily_bar
          WHERE symbol = :symbol AND session_date = :session_date
            AND provider = :provider
        )
        INSERT INTO ref.daily_bar (
          symbol, session_date, provider, open_px, high_px, low_px, close_px,
          volume, value_vnd, foreign_buy_val, foreign_sell_val, foreign_net_val, meta,
          fetched_at
        ) VALUES (
          :symbol, :session_date, :provider, :open_px, :high_px, :low_px, :close_px,
          :volume, :value_vnd, :foreign_buy_val, :foreign_sell_val, :foreign_net_val,
          CAST(:meta AS jsonb), CAST(:fetched_at AS timestamptz)
        )
        ON CONFLICT (symbol, session_date, provider) DO UPDATE SET
          open_px = EXCLUDED.open_px,
          high_px = EXCLUDED.high_px,
          low_px = EXCLUDED.low_px,
          close_px = EXCLUDED.close_px,
          volume = EXCLUDED.volume,
          value_vnd = EXCLUDED.value_vnd,
          foreign_buy_val = EXCLUDED.foreign_buy_val,
          foreign_sell_val = EXCLUDED.foreign_sell_val,
          foreign_net_val = EXCLUDED.foreign_net_val,
          meta = EXCLUDED.meta,
          fetched_at = EXCLUDED.fetched_at
        WHERE (
          ref.daily_bar.fetched_at IS NULL
          OR EXCLUDED.fetched_at >= ref.daily_bar.fetched_at
        ) AND (
          (
            ref.daily_bar.open_px,
            ref.daily_bar.high_px,
            ref.daily_bar.low_px,
            ref.daily_bar.close_px,
            ref.daily_bar.volume,
            ref.daily_bar.value_vnd,
            ref.daily_bar.foreign_buy_val,
            ref.daily_bar.foreign_sell_val,
            ref.daily_bar.foreign_net_val,
            ref.daily_bar.meta
          ) IS DISTINCT FROM (
            EXCLUDED.open_px,
            EXCLUDED.high_px,
            EXCLUDED.low_px,
            EXCLUDED.close_px,
            EXCLUDED.volume,
            EXCLUDED.value_vnd,
            EXCLUDED.foreign_buy_val,
            EXCLUDED.foreign_sell_val,
            EXCLUDED.foreign_net_val,
            EXCLUDED.meta
          )
          OR EXCLUDED.fetched_at > ref.daily_bar.fetched_at
          OR (ref.daily_bar.fetched_at IS NULL AND EXCLUDED.fetched_at IS NOT NULL)
        )
        RETURNING symbol, session_date, provider,
          NOT EXISTS (
            SELECT 1 FROM prior
            WHERE (prior.close_px, prior.volume, prior.value_vnd) IS NOT DISTINCT FROM (
              ref.daily_bar.close_px, ref.daily_bar.volume, ref.daily_bar.value_vnd
            )
          ) AS inputs_changed,
          NOT EXISTS (
            SELECT 1 FROM prior
            WHERE (
              prior.open_px, prior.high_px, prior.low_px, prior.close_px, prior.volume,
              prior.value_vnd, prior.foreign_buy_val, prior.foreign_sell_val,
              prior.foreign_net_val, prior.meta
            ) IS NOT DISTINCT FROM (
              ref.daily_bar.open_px, ref.daily_bar.high_px, ref.daily_bar.low_px,
              ref.daily_bar.close_px, ref.daily_bar.volume, ref.daily_bar.value_vnd,
              ref.daily_bar.foreign_buy_val, ref.daily_bar.foreign_sell_val,
              ref.daily_bar.foreign_net_val, ref.daily_bar.meta
            )
          ) AS content_changed,
          (SELECT close_px FROM prior) AS old_close,
          (SELECT volume FROM prior) AS old_volume,
          (SELECT value_vnd FROM prior) AS old_value,
          close_px, volume, value_vnd, open_px, high_px
        """
    )
    import json

    payloads = []
    for r in rows:
        d = r.model_dump()
        d["meta"] = json.dumps(d["meta"]) if d.get("meta") is not None else None
        payloads.append(d)
    # Per-row execute so RETURNING aggregates correctly (executemany drops rows).
    changed_inputs: list[tuple[str, date]] = []
    n = 0
    for payload in payloads:
        for row in conn.execute(sql, payload).fetchall():
            n += int(row.content_changed)
            if str(row.provider).upper() != "SSI":
                continue
            if row.inputs_changed:
                changed_inputs.append((str(row.symbol), row.session_date))
            is_index = row.open_px is None and row.high_px is None
            if (
                changes is not None
                and not is_index
                and row.old_close is not None
                and row.close_px is not None
                and row.old_close != row.close_px
            ):
                changes.append(
                    CloseChange(
                        symbol=str(row.symbol),
                        session_date=row.session_date,
                        old_close=row.old_close,
                        new_close=row.close_px,
                        old_volume=row.old_volume,
                        new_volume=row.volume,
                        old_value=row.old_value,
                        new_value=row.value_vnd,
                    )
                )
    if changed_inputs:
        from undercurrent.ops.stage_run import mark_engine_dirty_for_bars

        mark_engine_dirty_for_bars(conn, changed_inputs)
    return n


def ensure_instrument(conn: Connection, symbol: str, exchange: str, instrument_type: str) -> None:
    conn.execute(
        text(
            """
            INSERT INTO ref.instrument (symbol, exchange, instrument_type)
            VALUES (:symbol, :exchange, :instrument_type)
            ON CONFLICT (symbol) DO NOTHING
            """
        ),
        {"symbol": symbol, "exchange": exchange, "instrument_type": instrument_type},
    )


def _phase_transitions(details: dict[str, Any]) -> list[dict[str, Any]]:
    if "transitions" in details and isinstance(details["transitions"], list):
        return [dict(t) for t in details["transitions"] if isinstance(t, dict)]
    keys = ("from_status", "to_status", "clock_phase", "lag_s", "at")
    if any(k in details for k in keys):
        return [{k: details[k] for k in keys if k in details}]
    return []


def _merge_same_key_issues(existing: Issue, new: Issue) -> Issue:
    """Merge aggregate collisions; raise if non-aggregate details diverge."""
    from undercurrent.dq.types import AGGREGATE_ISSUE_TYPES

    if existing.issue_type == "PHASE_MISMATCH" or new.issue_type == "PHASE_MISMATCH":
        transitions = _phase_transitions(existing.details) + _phase_transitions(new.details)
        return Issue(
            issue_type="PHASE_MISMATCH",
            severity=new.severity,
            session_date=new.session_date,
            symbol=new.symbol,
            provider=new.provider or existing.provider,
            data_ts=new.data_ts or existing.data_ts,
            details={"transitions": transitions},
            run_id=new.run_id or existing.run_id,
            source=new.source or existing.source or "aggregate",
        )
    if existing.issue_type in AGGREGATE_ISSUE_TYPES:
        return new
    if existing.details == new.details and existing.severity == new.severity:
        return new
    msg = (
        f"conflicting dq_issue natural key "
        f"({existing.session_date!r}, {existing.issue_type!r}, "
        f"{existing.symbol!r}, {existing.source!r}) with differing details"
    )
    raise ValueError(msg)


def insert_issues(conn: Connection, issues: Sequence[Issue], *, run_id: str) -> int:
    """Upsert on natural key; replaces details/severity/run_id (F002 close-out)."""
    if not issues:
        return 0
    import json

    by_key: dict[tuple[Any, str, str | None, str], Issue] = {}
    for i in issues:
        if i.session_date is None:
            msg = "insert_issues: Issue.session_date is required"
            raise ValueError(msg)
        key = (i.session_date, i.issue_type, i.symbol, i.source or "pipeline")
        prev = by_key.get(key)
        by_key[key] = _merge_same_key_issues(prev, i) if prev is not None else i

    sql = text(
        """
        INSERT INTO ops.dq_issue (
          data_ts, session_date, provider, symbol, issue_type, severity,
          details, run_id, source
        ) VALUES (
          :data_ts, :session_date, :provider, :symbol, :issue_type, :severity,
          CAST(:details AS jsonb), :run_id, :source
        )
        ON CONFLICT (session_date, issue_type, symbol, source)
        DO UPDATE SET
          details = EXCLUDED.details,
          severity = EXCLUDED.severity,
          run_id = EXCLUDED.run_id,
          data_ts = EXCLUDED.data_ts,
          provider = EXCLUDED.provider,
          detected_at = now()
        """
    )
    payloads = [
        {
            "data_ts": i.data_ts,
            "session_date": i.session_date,
            "provider": i.provider,
            "symbol": i.symbol,
            "issue_type": i.issue_type,
            "severity": i.severity,
            "details": json.dumps(i.details),
            "run_id": run_id,
            "source": i.source or "pipeline",
        }
        for i in by_key.values()
    ]
    return conn.execute(sql, payloads).rowcount or 0


def count_quotes(engine: Engine, session_date: Any) -> int:
    with engine.connect() as conn:
        return int(
            conn.execute(
                text("SELECT count(*) FROM mkt.quote_snapshot WHERE session_date = :d"),
                {"d": session_date},
            ).scalar_one()
        )


def replace_bars_for_config(
    conn: Connection,
    *,
    session_date: Any,
    config_hash: str,
    rows: Sequence[dict[str, Any]],
) -> int:
    """Delete bars for (session_date, config_hash) then insert ``rows`` (one txn)."""
    from undercurrent.store.copy_insert import copy_analytics_bars
    from undercurrent.store.copy_stats import note_copy_fallback

    conn.execute(
        text(
            "DELETE FROM analytics.bar WHERE session_date = :d AND config_hash = :h"
        ),
        {"d": session_date, "h": config_hash},
    )
    if not rows:
        return 0
    try:
        with conn.begin_nested():
            return copy_analytics_bars(conn, rows)
    except Exception as exc:  # noqa: BLE001
        note_copy_fallback("analytics.bar", exc)
        sql = text(
            """
            INSERT INTO analytics.bar (
              bar_end, symbol, bar_sec, session_date, slot, config_hash,
              last_px, mid_px, vol, val, f_buy_val, f_sell_val,
              spread_ticks_twa, depth_bid_vnd_twa, depth_ask_vnd_twa,
              obi_twa, wobi_twa, ofi, cancel_bid, cancel_ask, exec_bid, exec_ask,
              open_interest, n_snapshots, quality_flags
            ) VALUES (
              :bar_end, :symbol, :bar_sec, :session_date, :slot, :config_hash,
              :last_px, :mid_px, :vol, :val, :f_buy_val, :f_sell_val,
              :spread_ticks_twa, :depth_bid_vnd_twa, :depth_ask_vnd_twa,
              :obi_twa, :wobi_twa, :ofi, :cancel_bid, :cancel_ask, :exec_bid, :exec_ask,
              :open_interest, :n_snapshots, :quality_flags
            )
            """
        )
        return conn.execute(sql, list(rows)).rowcount or 0


def count_bars_for_config(
    conn: Connection, *, session_date: Any, config_hash: str
) -> int:
    return int(
        conn.execute(
            text(
                "SELECT COUNT(*) FROM analytics.bar "
                "WHERE session_date = :d AND config_hash = :h"
            ),
            {"d": session_date, "h": config_hash},
        ).scalar()
        or 0
    )


def load_bars_for_config(
    conn: Connection, *, session_date: Any, config_hash: str
) -> list[dict[str, Any]]:
    """Load persisted bars for reuse (same shape as replace_bars_for_config rows)."""
    rows = conn.execute(
        text(
            """
            SELECT bar_end, symbol, bar_sec, session_date, slot, config_hash,
                   last_px, mid_px, vol, val, f_buy_val, f_sell_val,
                   spread_ticks_twa, depth_bid_vnd_twa, depth_ask_vnd_twa,
                   obi_twa, wobi_twa, ofi, cancel_bid, cancel_ask, exec_bid, exec_ask,
                   open_interest, n_snapshots, quality_flags
            FROM analytics.bar
            WHERE session_date = :d AND config_hash = :h
            ORDER BY symbol, bar_sec, bar_end
            """
        ),
        {"d": session_date, "h": config_hash},
    ).mappings().all()
    return [dict(r) for r in rows]


def append_engine_run_audit(
    conn: Connection,
    *,
    session_date: str,
    after_state: dict[str, Any],
) -> None:
    import json

    conn.execute(
        text(
            """
            INSERT INTO ops.audit_log (actor, action, entity, entity_id, after_state)
            VALUES ('SYSTEM', 'ENGINE_RUN', 'session_date', :eid, CAST(:after AS jsonb))
            """
        ),
        {"eid": session_date, "after": json.dumps(after_state)},
    )


def replace_metrics_for_config(
    conn: Connection,
    *,
    session_date: Any,
    config_hash: str,
    rows: Sequence[dict[str, Any]],
    name_prefix: str = "A.%",
) -> int:
    """Delete metrics for (session_date, config_hash, name LIKE prefix) then insert."""
    import json

    from undercurrent.store.copy_insert import copy_analytics_metrics
    from undercurrent.store.copy_stats import note_copy_fallback

    conn.execute(
        text(
            "DELETE FROM analytics.metric WHERE session_date = :d AND config_hash = :h "
            "AND name LIKE :pfx"
        ),
        {"d": session_date, "h": config_hash, "pfx": name_prefix},
    )
    if not rows:
        return 0
    payload = []
    for r in rows:
        details = r.get("details")
        payload.append(
            {
                **r,
                "details": json.dumps(details) if details is not None else None,
            }
        )
    try:
        with conn.begin_nested():
            return copy_analytics_metrics(conn, payload)
    except Exception as exc:  # noqa: BLE001
        note_copy_fallback("analytics.metric", exc)
        sql = text(
            """
            INSERT INTO analytics.metric (
              ts, symbol, name, value, session_date, details, config_hash
            ) VALUES (
              :ts, :symbol, :name, :value, :session_date, CAST(:details AS jsonb), :config_hash
            )
            """
        )
        return conn.execute(sql, payload).rowcount or 0


def replace_book_metrics_for_config(
    conn: Connection,
    *,
    session_date: Any,
    config_hash: str,
    rows: Sequence[dict[str, Any]],
) -> int:
    """Replace Module B metrics (name LIKE 'B.%')."""
    return replace_metrics_for_config(
        conn,
        session_date=session_date,
        config_hash=config_hash,
        rows=rows,
        name_prefix="B.%",
    )


def replace_book_events_for_config(
    conn: Connection,
    *,
    session_date: Any,
    config_hash: str,
    run_id: str,
    rows: Sequence[dict[str, Any]],
) -> int:
    """Delete book_event for (session_date, config_hash) then insert.

    Replace scope is (session_date, config_hash) — same as bar/metric/alert.
    ``run_id`` is stamped on the new rows only (not part of the DELETE key).
    Bug introduced in 19e240b scoped DELETE by run_id too, so every engine run
    appended a full copy.
    """
    import json

    from undercurrent.store.copy_insert import copy_book_events
    from undercurrent.store.copy_stats import note_copy_fallback

    conn.execute(
        text(
            "DELETE FROM analytics.book_event WHERE session_date = :d "
            "AND config_hash = :h"
        ),
        {"d": session_date, "h": config_hash},
    )
    if not rows:
        return 0
    payload = []
    for r in rows:
        details = r.get("details")
        if isinstance(details, str):
            try:
                details = json.loads(details)
            except json.JSONDecodeError:
                pass
        payload.append(
            {
                "ts": r["ts"],
                "symbol": r["symbol"],
                "kind": r["kind"],
                "side": r.get("side"),
                "price": r.get("price"),
                "qty": r.get("qty"),
                # Keep as dict for COPY; serialize only on SQL INSERT fallback
                "details": details,
                "session_date": r.get("session_date", session_date),
                "config_hash": r.get("config_hash", config_hash),
                "run_id": r.get("run_id", run_id),
            }
        )
    try:
        with conn.begin_nested():
            return copy_book_events(conn, payload)
    except Exception as exc:  # noqa: BLE001
        note_copy_fallback("analytics.book_event", exc)
        sql = text(
            """
            INSERT INTO analytics.book_event (
              ts, symbol, kind, side, price, qty, details,
              session_date, config_hash, run_id
            ) VALUES (
              :ts, :symbol, :kind, :side, :price, :qty, CAST(:details AS jsonb),
              :session_date, :config_hash, :run_id
            )
            """
        )
        fallback = []
        for row in payload:
            det = row["details"]
            fallback.append(
                {
                    **row,
                    "details": (
                        json.dumps(det)
                        if det is not None and not isinstance(det, str)
                        else det
                    ),
                }
            )
        return conn.execute(sql, fallback).rowcount or 0


def replace_alerts_for_config(
    conn: Connection,
    *,
    session_date: Any,
    config_hash: str,
    rows: Sequence[dict[str, Any]],
    module: str = "A",
) -> int:
    """Delete alerts for (session_date, config_hash, module) then insert.

    Rows may carry ``_local_id`` / memory ``parent_alert_id``; parents are
    remapped to DB ``alert_id`` via INSERT…RETURNING in creation order.
    Module B rows may include ``side`` (BID|ASK).
    """
    import json

    conn.execute(
        text(
            "DELETE FROM analytics.alert WHERE session_date = :d AND config_hash = :h "
            "AND module = :m"
        ),
        {"d": session_date, "h": config_hash, "m": module},
    )
    if not rows:
        return 0
    sql = text(
        """
        INSERT INTO analytics.alert (
          ts, session_date, symbol, module, alert_type, severity, explanation,
          run_id, config_hash, ended_at, parent_alert_id, side
        ) VALUES (
          :ts, :session_date, :symbol, :module, :alert_type, :severity,
          CAST(:explanation AS jsonb), :run_id, :config_hash, :ended_at,
          :parent_alert_id, :side
        )
        RETURNING alert_id
        """
    )
    local_to_db: dict[int, int] = {}
    n = 0
    for r in rows:
        exp = r.get("explanation")
        local_id = r.get("_local_id")
        mem_parent = r.get("parent_alert_id")
        parent_db = local_to_db.get(int(mem_parent)) if mem_parent is not None else None
        params = {
            "ts": r["ts"],
            "session_date": r["session_date"],
            "symbol": r["symbol"],
            "module": r["module"],
            "alert_type": r["alert_type"],
            "severity": r["severity"],
            "explanation": json.dumps(exp) if not isinstance(exp, str) else exp,
            "run_id": r["run_id"],
            "config_hash": r["config_hash"],
            "ended_at": r.get("ended_at"),
            "parent_alert_id": parent_db,
            "side": r.get("side"),
        }
        db_id = conn.execute(sql, params).scalar_one()
        if local_id is not None:
            local_to_db[int(local_id)] = int(db_id)
        n += 1
    return n


def load_sigma_d_by_symbol(
    conn: Connection,
    *,
    session_date: Any,
    symbols: Sequence[str],
    n_sessions: int = 60,
    mad_scale: float = 1.4826,
) -> dict[str, float]:
    """Robust σ_d of daily log closes from ref.daily_bar (prior sessions only)."""
    import math

    from undercurrent.analytics.stats import mad

    out: dict[str, float] = {}
    if not symbols:
        return out
    rows = conn.execute(
        text(
            """
            SELECT symbol, close_px FROM ref.daily_bar
            WHERE provider = 'SSI'
              AND session_date < :d
              AND symbol = ANY(:syms)
              AND close_px IS NOT NULL AND close_px > 0
            ORDER BY symbol, session_date DESC
            """
        ),
        {"d": session_date, "syms": list(symbols)},
    ).fetchall()
    by: dict[str, list[float]] = {}
    for sym, px in rows:
        lst = by.setdefault(str(sym), [])
        if len(lst) < n_sessions + 1:
            lst.append(float(px))
    for sym, closes_desc in by.items():
        closes = list(reversed(closes_desc))
        if len(closes) < 3:
            continue
        rets = [
            math.log(closes[i] / closes[i - 1])
            for i in range(1, len(closes))
            if closes[i - 1] > 0 and closes[i] > 0
        ]
        if len(rets) < 2:
            continue
        sd = mad_scale * mad(rets)
        if sd > 0.0:
            out[sym] = sd
    return out


def metrics_alerts_hash(
    metrics: Sequence[dict[str, Any]],
    alerts: Sequence[dict[str, Any]],
) -> str:
    """Canonical SHA256 of metrics+alerts for audit (F004).

    Content hash: omits run_id / git / created_at / serial ids; keeps config_hash.
    """
    import hashlib
    import json

    from undercurrent.common.content_hash import norm_content

    m = sorted(
        (norm_content(dict(r)) for r in metrics),
        key=lambda r: (r["symbol"], r["name"], r["ts"]),
    )
    a = sorted(
        (norm_content(dict(r)) for r in alerts),
        key=lambda r: (r["symbol"], r["alert_type"], r["ts"]),
    )
    blob = json.dumps({"metrics": m, "alerts": a}, separators=(",", ":"), default=str)
    return hashlib.sha256(blob.encode()).hexdigest()


def book_events_alerts_hash(
    events: Sequence[dict[str, Any]],
    metrics: Sequence[dict[str, Any]],
    alerts: Sequence[dict[str, Any]],
) -> str:
    """Canonical SHA256 of book events + B.* metrics + Module B alerts (F005).

    Content hash: omits run_id / git / created_at / serial ids; keeps config_hash.
    """
    import hashlib
    import json

    from undercurrent.common.content_hash import norm_content

    e = sorted(
        (norm_content(dict(r)) for r in events),
        key=lambda r: (r.get("symbol", ""), r.get("kind", ""), r.get("side", ""), r.get("ts", "")),
    )
    m = sorted(
        (norm_content(dict(r)) for r in metrics),
        key=lambda r: (r["symbol"], r["name"], r["ts"]),
    )
    a = sorted(
        (norm_content(dict(r)) for r in alerts),
        key=lambda r: (r["symbol"], r["alert_type"], r.get("side") or "", r["ts"]),
    )
    blob = json.dumps(
        {"events": e, "metrics": m, "alerts": a},
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(blob.encode()).hexdigest()


def insert_pretrade_audit(
    conn: Connection,
    *,
    actor: str,
    entity_id: str,
    after_state: dict[str, Any],
) -> None:
    """F006 — one ops.audit_log row per pretrade.record call."""
    import json

    conn.execute(
        text(
            """
            INSERT INTO ops.audit_log (actor, action, entity, entity_id, after_state)
            VALUES (:actor, 'PRETRADE', 'pretrade', :eid, CAST(:after AS jsonb))
            """
        ),
        {"actor": actor, "eid": entity_id, "after": json.dumps(after_state, default=str)},
    )


def fetch_book_as_of(
    conn: Connection,
    *,
    symbol: str,
    as_of: Any,
    provider: str = "NEO",
) -> dict[str, Any] | None:
    """Latest accepted equity quote ≤ as_of excluding STALE_REGRESS/STALE_BOOK."""
    row = conn.execute(
        text(
            """
            SELECT exchange_ts, recv_ts, phase,
                   bid_px_1, bid_qty_1, bid_px_2, bid_qty_2, bid_px_3, bid_qty_3,
                   ask_px_1, ask_qty_1, ask_px_2, ask_qty_2, ask_px_3, ask_qty_3,
                   ceil_px, floor_px, bronze_ref, quality_flags
            FROM mkt.quote_snapshot
            WHERE symbol = :s AND provider = :p AND exchange_ts <= :t
              AND NOT (quality_flags @> ARRAY['STALE_REGRESS']::text[])
              AND NOT (quality_flags @> ARRAY['STALE_BOOK']::text[])
            ORDER BY exchange_ts DESC
            LIMIT 1
            """
        ),
        {"s": symbol, "p": provider, "t": as_of},
    ).mappings().first()
    return dict(row) if row else None


def latest_f005_engine_run(
    conn: Connection,
    *,
    session_date: str,
    config_hash: str,
) -> dict[str, Any] | None:
    """Latest successful ENGINE_RUN audit for session_date + active config_hash.

    Returns ``{run_id, config_hash, ts, book_events_count}`` or None.
    """
    row = conn.execute(
        text(
            """
            SELECT ts, after_state
            FROM ops.audit_log
            WHERE action = 'ENGINE_RUN'
              AND entity = 'session_date'
              AND entity_id = :d
              AND after_state->>'config_hash' = :h
            ORDER BY ts DESC, log_id DESC
            LIMIT 1
            """
        ),
        {"d": session_date, "h": config_hash},
    ).mappings().first()
    if row is None:
        return None
    state = row["after_state"]
    if isinstance(state, str):
        import json

        state = json.loads(state)
    if not isinstance(state, dict):
        return None
    run_id = state.get("run_id")
    if not run_id:
        return None
    return {
        "run_id": str(run_id),
        "config_hash": str(state.get("config_hash") or config_hash),
        "ts": row["ts"],
        "book_events_count": int(state.get("book_events_count") or 0),
    }


def fetch_pulls_on_side(
    conn: Connection,
    *,
    symbol: str,
    side: str,
    as_of: Any,
    config_hash: str,
    run_id: str,
    window_sec: int = 300,
) -> list[dict[str, Any]]:
    """PULL book_events on consumed side in (as_of−window, as_of] for one F005 run."""
    rows = conn.execute(
        text(
            """
            SELECT event_id, ts, side, price, qty, details
            FROM analytics.book_event
            WHERE symbol = :s AND kind = 'PULL'
              AND UPPER(side) = UPPER(:side)
              AND config_hash = :h AND run_id = :r
              AND ts > :t0 AND ts <= :t1
            ORDER BY ts
            """
        ),
        {
            "s": symbol,
            "side": side,
            "h": config_hash,
            "r": run_id,
            "t0": as_of - timedelta(seconds=window_sec),
            "t1": as_of,
        },
    ).mappings().all()
    return [dict(r) for r in rows]


def fetch_active_trap(
    conn: Connection,
    *,
    symbol: str,
    side: str,
    as_of: Any,
    session_date: Any,
    config_hash: str,
) -> bool:
    """True if LIQUIDITY_TRAP alert for side is open at as_of (latest Module B)."""
    row = conn.execute(
        text(
            """
            SELECT 1 FROM analytics.alert
            WHERE session_date = :d AND config_hash = :h
              AND module = 'B' AND alert_type = 'LIQUIDITY_TRAP'
              AND symbol = :s AND UPPER(COALESCE(side, '')) = UPPER(:side)
              AND ts <= :t
              AND (ended_at IS NULL OR ended_at > :t)
            LIMIT 1
            """
        ),
        {
            "d": session_date,
            "h": config_hash,
            "s": symbol,
            "side": side,
            "t": as_of,
        },
    ).first()
    return row is not None


def fetch_thin_and_tau(
    conn: Connection,
    *,
    symbol: str,
    side: str,
    as_of: Any,
    session_date: Any,
    config_hash: str,
) -> tuple[bool, float | None]:
    """Latest B.thin_book and B.tau_rec_* at or before as_of for the side."""
    thin_name = "B.thin_book"
    tau_name = "B.tau_rec_ask" if side.upper() == "ASK" else "B.tau_rec_bid"
    thin_row = conn.execute(
        text(
            """
            SELECT value FROM analytics.metric
            WHERE session_date = :d AND config_hash = :h
              AND symbol = :s AND name = :n AND ts <= :t
            ORDER BY ts DESC LIMIT 1
            """
        ),
        {
            "d": session_date,
            "h": config_hash,
            "s": symbol,
            "n": thin_name,
            "t": as_of,
        },
    ).first()
    tau_row = conn.execute(
        text(
            """
            SELECT value FROM analytics.metric
            WHERE session_date = :d AND config_hash = :h
              AND symbol = :s AND name = :n AND ts <= :t
            ORDER BY ts DESC LIMIT 1
            """
        ),
        {
            "d": session_date,
            "h": config_hash,
            "s": symbol,
            "n": tau_name,
            "t": as_of,
        },
    ).first()
    thin = bool(thin_row and thin_row[0] is not None and float(thin_row[0]) >= 0.5)
    tau = float(tau_row[0]) if tau_row and tau_row[0] is not None else None
    return thin, tau


def ensure_sim_order_seq_at_least_max(conn: Connection) -> int:
    """Bump exec.sim_order_order_id_seq up to MAX(order_id); never rewind.

    Repairs accidental ``setval`` rewinds that would reuse ids. Safe no-op when
    the sequence is already ahead of MAX(order_id).
    """
    mx = int(
        conn.execute(text("SELECT COALESCE(MAX(order_id), 0) FROM exec.sim_order")).scalar()
        or 0
    )
    if mx <= 0:
        return 0
    conn.execute(
        text(
            "SELECT setval(pg_get_serial_sequence('exec.sim_order', 'order_id'), "
            ":m, true)"
        ),
        {"m": mx},
    )
    return mx


def insert_sim_order(conn: Connection, row: dict[str, Any]) -> int:
    """Insert exec.sim_order; returns sequence-assigned order_id. F007 stub.

    Refuses hand-picked ``order_id`` keys (never impersonate earlier records).
    """
    if "order_id" in row:
        msg = "insert_sim_order refuses explicit order_id; let the sequence assign"
        raise ValueError(msg)
    payload = dict(row)
    payload.setdefault("notes", None)
    ensure_sim_order_seq_at_least_max(conn)
    res = conn.execute(
        text(
            """
            INSERT INTO exec.sim_order (
                portfolio_id, symbol, side, qty, limit_px, participation,
                decision_ts, arrival_ts, status, pretrade, tca, run_id,
                is_simulated, research_mode, gate_overall,
                reserve_cash_vnd, reserve_qty, notes
            ) VALUES (
                :portfolio_id, :symbol, :side, :qty, :limit_px, :participation,
                :decision_ts, :arrival_ts, :status, CAST(:pretrade AS jsonb),
                CAST(:tca AS jsonb), :run_id, TRUE, :research_mode, :gate_overall,
                :reserve_cash_vnd, :reserve_qty, :notes
            ) RETURNING order_id
            """
        ),
        payload,
    )
    return int(res.scalar_one())


def insert_sim_fill(conn: Connection, row: dict[str, Any]) -> int:
    payload = dict(row)
    payload.setdefault("config_hash", "")
    res = conn.execute(
        text(
            """
            INSERT INTO exec.sim_fill (order_id, ts, px, qty, fee_vnd, config_hash)
            VALUES (:order_id, :ts, :px, :qty, :fee_vnd, :config_hash)
            RETURNING fill_id
            """
        ),
        payload,
    )
    return int(res.scalar_one())


def update_sim_order(conn: Connection, order_id: int, fields: dict[str, Any]) -> None:
    if not fields:
        return
    parts: list[str] = []
    params: dict[str, Any] = {"order_id": order_id}
    for k, v in fields.items():
        if k == "tca":
            if v is None:
                parts.append("tca = NULL")
            else:
                parts.append("tca = CAST(:tca AS jsonb)")
                params["tca"] = v
        elif k == "pretrade":
            if v is None:
                parts.append("pretrade = NULL")
            else:
                parts.append("pretrade = CAST(:pretrade AS jsonb)")
                params["pretrade"] = v if isinstance(v, str) else __import__("json").dumps(v)
        else:
            parts.append(f"{k} = :{k}")
            params[k] = v
    cols = ", ".join(parts)
    conn.execute(text(f"UPDATE exec.sim_order SET {cols} WHERE order_id = :order_id"), params)


def find_sim_order_by_pretrade_hash(
    conn: Connection, *, result_hash: str, portfolio_id: int
) -> dict[str, Any] | None:
    """Idempotency key: same pretrade result_hash + portfolio → existing order."""
    row = conn.execute(
        text(
            """
            SELECT * FROM exec.sim_order
            WHERE portfolio_id = :pid
              AND pretrade->>'result_hash' = :rh
              AND status IN ('WORKING', 'FILLED', 'PARTIAL', 'PARTIAL_EOD', 'CANCELLED')
            ORDER BY order_id ASC
            LIMIT 1
            """
        ),
        {"pid": portfolio_id, "rh": result_hash},
    ).mappings().first()
    return dict(row) if row else None


def cancel_working_sim_order(conn: Connection, *, order_id: int) -> dict[str, Any]:
    """Cancel WORKING order with zero fills; release reserves. Raises ValueError on conflict."""
    row = conn.execute(
        text("SELECT * FROM exec.sim_order WHERE order_id = :id FOR UPDATE"),
        {"id": order_id},
    ).mappings().first()
    if not row:
        raise LookupError("unknown_order")
    status = str(row["status"] or "")
    if status != "WORKING":
        raise ValueError(f"not_working:{status}")
    n_fills = conn.execute(
        text("SELECT COUNT(*)::int FROM exec.sim_fill WHERE order_id = :id"),
        {"id": order_id},
    ).scalar()
    if int(n_fills or 0) > 0:
        raise ValueError("has_fills")
    update_sim_order(
        conn,
        order_id,
        {
            "status": "CANCELLED",
            "reserve_cash_vnd": 0,
            "reserve_qty": 0,
        },
    )
    out = conn.execute(
        text("SELECT * FROM exec.sim_order WHERE order_id = :id"),
        {"id": order_id},
    ).mappings().first()
    return dict(out) if out else dict(row)


def load_working_orders(conn: Connection, *, symbol: str | None = None) -> list[Any]:
    q = """
        SELECT * FROM exec.sim_order
        WHERE status = 'WORKING' AND research_mode = FALSE
    """
    params: dict[str, Any] = {}
    if symbol:
        q += " AND symbol = :symbol"
        params["symbol"] = symbol
    return list(conn.execute(text(q), params).mappings())


def load_sim_order(conn: Connection, order_id: int) -> Any | None:
    row = conn.execute(
        text("SELECT * FROM exec.sim_order WHERE order_id = :oid"),
        {"oid": order_id},
    ).mappings().first()
    return row


def load_sim_fills(
    conn: Connection, order_id: int, *, config_hash: str | None = None
) -> list[Any]:
    """Load fills for an order; default to current engine config_hash."""
    from undercurrent.execution.integrity import active_engine_config_hash

    chash = config_hash or active_engine_config_hash()
    return list(
        conn.execute(
            text(
                "SELECT * FROM exec.sim_fill WHERE order_id = :oid "
                "AND config_hash = :h ORDER BY ts, fill_id"
            ),
            {"oid": order_id, "h": chash},
        ).mappings()
    )


def load_ledger_fills(
    conn: Connection,
    *,
    config_hash: str,
    before: Any | None = None,
    until: Any | None = None,
    portfolio_id: int | None = None,
) -> list[Any]:
    """Non-research fills joined to order side/symbol, ordered by (ts, fill_id)."""
    clauses = ["o.research_mode = FALSE"]
    params: dict[str, Any] = {"h": config_hash}
    if config_hash:
        clauses.append("(f.config_hash = :h OR f.config_hash = '')")
    if before is not None:
        clauses.append("f.ts < :before")
        params["before"] = before
    if until is not None:
        clauses.append("f.ts <= :until")
        params["until"] = until
    if portfolio_id is not None:
        clauses.append("o.portfolio_id = :pid")
        params["pid"] = portfolio_id
    where = " AND ".join(clauses)
    return list(
        conn.execute(
            text(
                f"""
                SELECT f.fill_id, f.order_id, f.ts, f.px, f.qty, f.fee_vnd, f.config_hash,
                       o.side, o.symbol
                FROM exec.sim_fill f
                JOIN exec.sim_order o ON o.order_id = f.order_id
                WHERE {where}
                ORDER BY f.ts, f.fill_id
                """
            ),
            params,
        ).mappings()
    )


def load_working_reserves_before(
    conn: Connection,
    *,
    before: Any,
    portfolio_id: int | None = None,
) -> list[Any]:
    """WORKING non-research orders with arrival_ts < before (overnight carry).

    Caller must filter day orders via ``should_carry_overnight`` — only GTC
    (or same-session) reserves apply on a later session_date.
    """
    params: dict[str, Any] = {"before": before}
    extra = ""
    if portfolio_id is not None:
        extra = " AND portfolio_id = :pid"
        params["pid"] = portfolio_id
    return list(
        conn.execute(
            text(
                f"""
                SELECT order_id, side, symbol, reserve_cash_vnd, reserve_qty,
                       arrival_ts, decision_ts, qty, participation, limit_px,
                       gate_overall, pretrade
                FROM exec.sim_order
                WHERE status = 'WORKING' AND research_mode = FALSE
                  AND arrival_ts < :before
                  {extra}
                ORDER BY arrival_ts, order_id
                """
            ),
            params,
        ).mappings()
    )


def list_sim_session_dates_after(
    conn: Connection,
    *,
    after: Any,
    config_hash: str,
    portfolio_id: int | None = None,
) -> list[Any]:
    """Distinct HCM session dates > after that have non-research fills or snapshots."""
    params: dict[str, Any] = {"after": after, "h": config_hash}
    pid_clause = ""
    if portfolio_id is not None:
        pid_clause = " AND o.portfolio_id = :pid"
        params["pid"] = portfolio_id
    rows = conn.execute(
        text(
            f"""
            SELECT DISTINCT (f.ts AT TIME ZONE 'Asia/Ho_Chi_Minh')::date AS d
            FROM exec.sim_fill f
            JOIN exec.sim_order o ON o.order_id = f.order_id
            WHERE o.research_mode = FALSE
              AND (f.config_hash = :h OR f.config_hash = '')
              AND (f.ts AT TIME ZONE 'Asia/Ho_Chi_Minh')::date > :after
              {pid_clause}
            ORDER BY 1
            """
        ),
        params,
    ).fetchall()
    dates = [r[0] for r in rows]
    if portfolio_id is not None:
        snap = conn.execute(
            text(
                """
                SELECT DISTINCT (ts AT TIME ZONE 'Asia/Ho_Chi_Minh')::date AS d
                FROM risk.portfolio_snapshot
                WHERE portfolio_id = :pid
                  AND (ts AT TIME ZONE 'Asia/Ho_Chi_Minh')::date > :after
                ORDER BY 1
                """
            ),
            {"pid": portfolio_id, "after": after},
        ).fetchall()
        for r in snap:
            if r[0] not in dates:
                dates.append(r[0])
        dates = sorted(dates)
    return dates


def clear_session_fills_for_orders(
    conn: Connection,
    *,
    order_ids: list[int],
    config_hash: str,
    session_start_ts: Any,
) -> None:
    """Delete fills on/after session start for given orders + config (REPLAY day slice)."""
    for oid in order_ids:
        conn.execute(
            text(
                """
                DELETE FROM exec.sim_fill
                WHERE order_id = :oid
                  AND ts >= :start
                  AND (config_hash = :h OR (:h <> '' AND config_hash = ''))
                """
            ),
            {"oid": oid, "start": session_start_ts, "h": config_hash},
        )


def has_opposite_working(
    conn: Connection, *, symbol: str, side: str
) -> bool:
    opp = "SELL" if side.upper() == "BUY" else "BUY"
    row = conn.execute(
        text(
            """
            SELECT 1 FROM exec.sim_order
            WHERE symbol = :symbol AND side = :side AND status = 'WORKING'
              AND research_mode = FALSE
            LIMIT 1
            """
        ),
        {"symbol": symbol, "side": opp},
    ).first()
    return row is not None


def ensure_sim_portfolio(conn: Connection, path: Path | str) -> tuple[int, str]:
    """Look up or seed ``risk.portfolio`` from portfolio_init.yaml.

    Returns ``(portfolio_id, code)``. Cash/holdings are inserted only on first create.
    """
    import yaml
    from pydantic import ValidationError

    from undercurrent.risk.portfolio import PortfolioYaml

    p = Path(path)
    raw = yaml.safe_load(p.read_text(encoding="utf-8"))
    try:
        model = PortfolioYaml.model_validate(raw)
    except ValidationError as e:
        msg = f"invalid portfolio config {p}: {e}"
        raise ValueError(msg) from e
    code = str(model.code).strip() or "sim_default"
    existing = conn.execute(
        text("SELECT portfolio_id FROM risk.portfolio WHERE code = :code"),
        {"code": code},
    ).scalar()
    if existing is not None:
        return int(existing), code

    pid = conn.execute(
        text(
            """
            INSERT INTO risk.portfolio (code, name, cash_vnd)
            VALUES (:code, :name, :cash)
            RETURNING portfolio_id
            """
        ),
        {"code": code, "name": model.name, "cash": model.cash_vnd},
    ).scalar_one()
    for h in model.holdings:
        ensure_instrument(conn, h.symbol, "HOSE", "EQUITY")
        conn.execute(
            text(
                """
                INSERT INTO risk.position (portfolio_id, symbol, qty, qty_settled, avg_px)
                VALUES (:pid, :sym, :qty, :settled, 0)
                ON CONFLICT (portfolio_id, symbol) DO NOTHING
                """
            ),
            {
                "pid": int(pid),
                "sym": h.symbol,
                "qty": int(h.settled_qty + h.unsettled_qty),
                "settled": int(h.settled_qty),
            },
        )
    return int(pid), code


def feed_health_from_db(
    conn: Connection,
    *,
    session_date: str,
    as_of: Any,
    symbols: Sequence[str],
    provider: str = "NEO",
) -> dict[str, Any]:
    """Indexed silver feed health ≤ as_of (no bronze scan).

    Returns keys: feed_last_recv, last_recv_by_symbol, p99_gap_by_symbol, in_disconnect.
    """
    want = [str(s).upper() for s in symbols]
    feed_last = conn.execute(
        text(
            """
            SELECT MAX(recv_ts)
            FROM mkt.quote_snapshot
            WHERE session_date = CAST(:d AS date)
              AND provider = :p
              AND recv_ts <= :t
            """
        ),
        {"d": session_date, "p": provider, "t": as_of},
    ).scalar()

    last_by: dict[str, Any] = {}
    p99_by: dict[str, float] = {}
    if want:
        rows = conn.execute(
            text(
                """
                SELECT symbol, MAX(recv_ts) AS last_recv
                FROM mkt.quote_snapshot
                WHERE session_date = CAST(:d AS date)
                  AND provider = :p
                  AND recv_ts <= :t
                  AND symbol = ANY(:syms)
                GROUP BY symbol
                """
            ),
            {"d": session_date, "p": provider, "t": as_of, "syms": want},
        ).mappings()
        for r in rows:
            last_by[str(r["symbol"]).upper()] = r["last_recv"]

        # p99 from last ≤500 quotes ≤ as_of (indexed; avoid full-day scan)
        for sym in want:
            gap = conn.execute(
                text(
                    """
                    WITH recent AS (
                      SELECT recv_ts
                      FROM mkt.quote_snapshot
                      WHERE session_date = CAST(:d AS date)
                        AND provider = :p
                        AND symbol = :s
                        AND recv_ts <= :t
                      ORDER BY recv_ts DESC
                      LIMIT 500
                    ),
                    ordered AS (
                      SELECT EXTRACT(EPOCH FROM (recv_ts - LAG(recv_ts)
                               OVER (ORDER BY recv_ts))) AS gap_s
                      FROM recent
                    )
                    SELECT percentile_cont(0.99) WITHIN GROUP (ORDER BY gap_s)
                    FROM ordered
                    WHERE gap_s IS NOT NULL
                    """
                ),
                {"d": session_date, "p": provider, "t": as_of, "s": sym},
            ).scalar()
            if gap is not None:
                p99_by[sym] = float(gap)

    in_disc = False
    # Prefer ops.conn_event; fall back to WS_DISCONNECT dq_issue windows
    conn_rows = list(
        conn.execute(
            text(
                """
                SELECT ts, event
                FROM ops.conn_event
                WHERE provider = :p
                  AND ts >= CAST(:d AS date)
                  AND ts < CAST(:d AS date) + INTERVAL '1 day'
                ORDER BY ts
                """
            ),
            {"p": provider, "d": session_date},
        ).mappings()
    )
    if conn_rows:
        open_start = None
        for r in conn_rows:
            ev = str(r["event"] or "")
            ts = r["ts"]
            if ev == "disconnect":
                open_start = ts
            elif ev == "connected" and open_start is not None:
                if open_start <= as_of and as_of <= ts:
                    in_disc = True
                    break
                open_start = None
        if open_start is not None and open_start <= as_of:
            in_disc = True
    else:
        dq = conn.execute(
            text(
                """
                SELECT 1
                FROM ops.dq_issue
                WHERE session_date = CAST(:d AS date)
                  AND issue_type = 'WS_DISCONNECT'
                  AND (data_ts IS NULL OR data_ts <= :t)
                  AND severity IN ('WARN', 'ERROR')
                LIMIT 1
                """
            ),
            {"d": session_date, "t": as_of},
        ).first()
        in_disc = dq is not None

    return {
        "feed_last_recv": feed_last,
        "last_recv_by_symbol": last_by,
        "p99_gap_by_symbol": p99_by,
        "in_disconnect": in_disc,
    }


def insert_portfolio_snapshot(conn: Connection, row: dict[str, Any]) -> None:
    conn.execute(
        text(
            """
            INSERT INTO risk.portfolio_snapshot (
                ts, portfolio_id, nav, hhi, top1, top3, max_liq_days, details
            ) VALUES (
                :ts, :portfolio_id, :nav, :hhi, :top1, :top3, :max_liq_days,
                CAST(:details AS jsonb)
            )
            ON CONFLICT (portfolio_id, ts) DO UPDATE SET
                nav = EXCLUDED.nav, hhi = EXCLUDED.hhi, top1 = EXCLUDED.top1,
                top3 = EXCLUDED.top3, max_liq_days = EXCLUDED.max_liq_days,
                details = EXCLUDED.details
            """
        ),
        row,
    )


def resolve_portfolio_id(conn: Connection, name: str) -> tuple[int, str] | None:
    """Resolve risk.portfolio by code or name. Returns (portfolio_id, code) or None."""
    row = conn.execute(
        text(
            """
            SELECT portfolio_id, code FROM risk.portfolio
            WHERE code = :n OR name = :n
            ORDER BY CASE WHEN code = :n THEN 0 ELSE 1 END
            LIMIT 1
            """
        ),
        {"n": name},
    ).mappings().first()
    if row is None:
        return None
    return int(row["portfolio_id"]), str(row["code"])


def reset_sim_portfolio(
    conn: Connection,
    *,
    portfolio_name: str,
    init_path: Path | str,
    yes: bool,
    i_am_levianth: bool = False,
) -> dict[str, Any]:
    """Delete NON-research sim orders/fills/snapshots; re-seed cash/holdings from YAML.

    Never touches research_mode rows. Refuses when yes=False (dry counts only).
    ``code=sim_default`` requires ``i_am_levianth=True`` (owner only).
    Never rewinds ``exec.sim_order_order_id_seq`` (may bump up to MAX after apply).
    """
    import yaml
    from pydantic import ValidationError
    from sqlalchemy.engine.url import make_url

    from undercurrent.common.settings import get_settings
    from undercurrent.risk.portfolio import PortfolioYaml

    db_name = make_url(get_settings().database_url).database or ""
    # Unit/agent safety: never mutate the named dev DB unless owner override.
    if db_name == "undercurrent" and not i_am_levianth:
        msg = (
            "refusing portfolio_reset against database 'undercurrent' "
            "(dev DB). Use undercurrent_test / a scratch DB, or pass --i-am-levianth"
        )
        raise ValueError(msg)

    resolved = resolve_portfolio_id(conn, portfolio_name)
    if resolved is None:
        msg = f"portfolio not found: {portfolio_name!r}"
        raise ValueError(msg)
    pid, code = resolved
    if code == "sim_default" and not i_am_levianth:
        msg = (
            "refusing to reset portfolio code=sim_default without --i-am-levianth "
            "(owner only). Create a scratch portfolio for experiments."
        )
        raise ValueError(msg)
    p = Path(init_path)
    raw = yaml.safe_load(p.read_text(encoding="utf-8"))
    try:
        model = PortfolioYaml.model_validate(raw)
    except ValidationError as e:
        msg = f"invalid portfolio config {p}: {e}"
        raise ValueError(msg) from e

    n_orders = int(
        conn.execute(
            text(
                """
                SELECT count(*) FROM exec.sim_order
                WHERE portfolio_id = :pid AND research_mode = FALSE
                """
            ),
            {"pid": pid},
        ).scalar()
        or 0
    )
    n_fills = int(
        conn.execute(
            text(
                """
                SELECT count(*) FROM exec.sim_fill f
                JOIN exec.sim_order o ON o.order_id = f.order_id
                WHERE o.portfolio_id = :pid AND o.research_mode = FALSE
                """
            ),
            {"pid": pid},
        ).scalar()
        or 0
    )
    n_snaps = int(
        conn.execute(
            text(
                "SELECT count(*) FROM risk.portfolio_snapshot WHERE portfolio_id = :pid"
            ),
            {"pid": pid},
        ).scalar()
        or 0
    )
    n_research = int(
        conn.execute(
            text(
                """
                SELECT count(*) FROM exec.sim_order
                WHERE portfolio_id = :pid AND research_mode = TRUE
                """
            ),
            {"pid": pid},
        ).scalar()
        or 0
    )
    counts = {
        "portfolio_id": pid,
        "code": code,
        "orders": n_orders,
        "fills": n_fills,
        "snapshots": n_snaps,
        "research_orders_kept": n_research,
        "applied": False,
    }
    if not yes:
        return counts

    conn.execute(
        text(
            """
            DELETE FROM exec.sim_fill f
            USING exec.sim_order o
            WHERE f.order_id = o.order_id
              AND o.portfolio_id = :pid
              AND o.research_mode = FALSE
            """
        ),
        {"pid": pid},
    )
    conn.execute(
        text(
            """
            DELETE FROM exec.sim_order
            WHERE portfolio_id = :pid AND research_mode = FALSE
            """
        ),
        {"pid": pid},
    )
    conn.execute(
        text("DELETE FROM risk.portfolio_snapshot WHERE portfolio_id = :pid"),
        {"pid": pid},
    )
    conn.execute(
        text("DELETE FROM risk.position WHERE portfolio_id = :pid"),
        {"pid": pid},
    )
    conn.execute(
        text(
            """
            UPDATE risk.portfolio
            SET cash_vnd = :cash, name = :name
            WHERE portfolio_id = :pid
            """
        ),
        {"pid": pid, "cash": model.cash_vnd, "name": model.name},
    )
    for h in model.holdings:
        ensure_instrument(conn, h.symbol, "HOSE", "EQUITY")
        conn.execute(
            text(
                """
                INSERT INTO risk.position (portfolio_id, symbol, qty, qty_settled, avg_px)
                VALUES (:pid, :sym, :qty, :settled, 0)
                """
            ),
            {
                "pid": pid,
                "sym": h.symbol,
                "qty": int(h.settled_qty + h.unsettled_qty),
                "settled": int(h.settled_qty),
            },
        )
    # Repair accidental sequence rewinds; never lower the sequence.
    ensure_sim_order_seq_at_least_max(conn)
    counts["applied"] = True
    return counts

