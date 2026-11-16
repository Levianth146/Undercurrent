"""Batched silver inserts with ON CONFLICT DO NOTHING (FR-015)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

from undercurrent.dq.types import Issue
from undercurrent.normalize.models import (
    DailyBar,
    ForeignSnapshot,
    FutureSnapshot,
    IndexSnapshot,
    QuoteSnapshot,
)

# Re-insert policy for ops.dq_issue: no natural unique key — callers may delete
# by (session_date, run_id) before insert, or accept append-only issues per run.


def insert_quotes(conn: Connection, rows: Sequence[QuoteSnapshot]) -> int:
    if not rows:
        return 0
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


def upsert_daily_bars(conn: Connection, rows: Sequence[DailyBar]) -> int:
    if not rows:
        return 0
    sql = text(
        """
        INSERT INTO ref.daily_bar (
          symbol, session_date, provider, open_px, high_px, low_px, close_px,
          volume, value_vnd, foreign_buy_val, foreign_sell_val, foreign_net_val, meta
        ) VALUES (
          :symbol, :session_date, :provider, :open_px, :high_px, :low_px, :close_px,
          :volume, :value_vnd, :foreign_buy_val, :foreign_sell_val, :foreign_net_val,
          CAST(:meta AS jsonb)
        )
        ON CONFLICT (symbol, session_date, provider) DO NOTHING
        """
    )
    import json

    payloads = []
    for r in rows:
        d = r.model_dump()
        d["meta"] = json.dumps(d["meta"]) if d.get("meta") is not None else None
        payloads.append(d)
    return conn.execute(sql, payloads).rowcount or 0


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


def insert_issues(conn: Connection, issues: Sequence[Issue], *, run_id: str) -> int:
    if not issues:
        return 0
    sql = text(
        """
        INSERT INTO ops.dq_issue (
          data_ts, session_date, provider, symbol, issue_type, severity, details, run_id
        ) VALUES (
          :data_ts, :session_date, :provider, :symbol, :issue_type, :severity,
          CAST(:details AS jsonb), :run_id
        )
        """
    )
    import json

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
        }
        for i in issues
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
    conn.execute(
        text(
            "DELETE FROM analytics.bar WHERE session_date = :d AND config_hash = :h"
        ),
        {"d": session_date, "h": config_hash},
    )
    if not rows:
        return 0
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
) -> int:
    """Delete Module A metrics for (session_date, config_hash) then insert."""
    import json

    conn.execute(
        text(
            "DELETE FROM analytics.metric WHERE session_date = :d AND config_hash = :h "
            "AND name LIKE 'A.%'"
        ),
        {"d": session_date, "h": config_hash},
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


def replace_alerts_for_config(
    conn: Connection,
    *,
    session_date: Any,
    config_hash: str,
    rows: Sequence[dict[str, Any]],
) -> int:
    """Delete Module A alerts for (session_date, config_hash) then insert."""
    import json

    conn.execute(
        text(
            "DELETE FROM analytics.alert WHERE session_date = :d AND config_hash = :h "
            "AND module = 'A'"
        ),
        {"d": session_date, "h": config_hash},
    )
    if not rows:
        return 0
    payload = []
    for r in rows:
        exp = r.get("explanation")
        payload.append(
            {
                **r,
                "explanation": json.dumps(exp) if not isinstance(exp, str) else exp,
            }
        )
    sql = text(
        """
        INSERT INTO analytics.alert (
          ts, session_date, symbol, module, alert_type, severity, explanation,
          run_id, config_hash, ended_at, parent_alert_id
        ) VALUES (
          :ts, :session_date, :symbol, :module, :alert_type, :severity,
          CAST(:explanation AS jsonb), :run_id, :config_hash, :ended_at, :parent_alert_id
        )
        """
    )
    return conn.execute(sql, payload).rowcount or 0


def metrics_alerts_hash(
    metrics: Sequence[dict[str, Any]],
    alerts: Sequence[dict[str, Any]],
) -> str:
    """Canonical SHA256 of metrics+alerts for audit (F004)."""
    import hashlib
    import json
    from datetime import datetime

    def _norm(obj: Any) -> Any:
        if isinstance(obj, datetime):
            return obj.isoformat()
        if isinstance(obj, dict):
            return {k: _norm(obj[k]) for k in sorted(obj)}
        if isinstance(obj, list):
            return [_norm(x) for x in obj]
        return obj

    m = sorted((_norm(dict(r)) for r in metrics), key=lambda r: (r["symbol"], r["name"], r["ts"]))
    a = sorted(
        (_norm(dict(r)) for r in alerts),
        key=lambda r: (r["symbol"], r["alert_type"], r["ts"]),
    )
    blob = json.dumps({"metrics": m, "alerts": a}, separators=(",", ":"), default=str)
    return hashlib.sha256(blob.encode()).hexdigest()
