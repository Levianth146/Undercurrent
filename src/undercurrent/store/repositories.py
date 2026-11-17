"""Batched silver inserts with ON CONFLICT DO NOTHING (FR-015)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import timedelta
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

# ops.dq_issue: unique (session_date, issue_type, coalesce(symbol,''), source)
# — insert_issues upserts so re-ingest replaces details/count.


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
          meta = EXCLUDED.meta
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
    name_prefix: str = "A.%",
) -> int:
    """Delete metrics for (session_date, config_hash, name LIKE prefix) then insert."""
    import json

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
    """Delete book_event for (session_date, config_hash, run_id) then insert."""
    import json

    conn.execute(
        text(
            "DELETE FROM analytics.book_event WHERE session_date = :d "
            "AND config_hash = :h AND run_id = :r"
        ),
        {"d": session_date, "h": config_hash, "r": run_id},
    )
    if not rows:
        return 0
    payload = []
    for r in rows:
        details = r.get("details")
        payload.append(
            {
                "ts": r["ts"],
                "symbol": r["symbol"],
                "kind": r["kind"],
                "side": r.get("side"),
                "price": r.get("price"),
                "qty": r.get("qty"),
                "details": (
                    json.dumps(details)
                    if details is not None and not isinstance(details, str)
                    else details
                ),
                "session_date": r.get("session_date", session_date),
                "config_hash": r.get("config_hash", config_hash),
                "run_id": r.get("run_id", run_id),
            }
        )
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
    return conn.execute(sql, payload).rowcount or 0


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


def book_events_alerts_hash(
    events: Sequence[dict[str, Any]],
    metrics: Sequence[dict[str, Any]],
    alerts: Sequence[dict[str, Any]],
) -> str:
    """Canonical SHA256 of book events + B.* metrics + Module B alerts (F005)."""
    import hashlib
    import json
    from datetime import datetime

    def _norm(obj: Any) -> Any:
        if isinstance(obj, datetime):
            return obj.isoformat()
        if isinstance(obj, dict):
            return {k: _norm(obj[k]) for k in sorted(obj) if not str(k).startswith("_")}
        if isinstance(obj, list):
            return [_norm(x) for x in obj]
        return obj

    e = sorted(
        (_norm(dict(r)) for r in events),
        key=lambda r: (r.get("symbol", ""), r.get("kind", ""), r.get("side", ""), r.get("ts", "")),
    )
    m = sorted(
        (_norm(dict(r)) for r in metrics),
        key=lambda r: (r["symbol"], r["name"], r["ts"]),
    )
    a = sorted(
        (_norm(dict(r)) for r in alerts),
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


def insert_sim_order(conn: Connection, row: dict[str, Any]) -> int:
    """Insert exec.sim_order; returns order_id. F007 stub."""
    res = conn.execute(
        text(
            """
            INSERT INTO exec.sim_order (
                portfolio_id, symbol, side, qty, limit_px, participation,
                decision_ts, arrival_ts, status, pretrade, tca, run_id,
                is_simulated, research_mode, gate_overall,
                reserve_cash_vnd, reserve_qty
            ) VALUES (
                :portfolio_id, :symbol, :side, :qty, :limit_px, :participation,
                :decision_ts, :arrival_ts, :status, CAST(:pretrade AS jsonb),
                CAST(:tca AS jsonb), :run_id, TRUE, :research_mode, :gate_overall,
                :reserve_cash_vnd, :reserve_qty
            ) RETURNING order_id
            """
        ),
        row,
    )
    return int(res.scalar_one())


def insert_sim_fill(conn: Connection, row: dict[str, Any]) -> int:
    res = conn.execute(
        text(
            """
            INSERT INTO exec.sim_fill (order_id, ts, px, qty, fee_vnd)
            VALUES (:order_id, :ts, :px, :qty, :fee_vnd)
            RETURNING fill_id
            """
        ),
        row,
    )
    return int(res.scalar_one())


def update_sim_order(conn: Connection, order_id: int, fields: dict[str, Any]) -> None:
    if not fields:
        return
    cols = ", ".join(f"{k} = :{k}" for k in fields)
    params = dict(fields)
    params["order_id"] = order_id
    conn.execute(text(f"UPDATE exec.sim_order SET {cols} WHERE order_id = :order_id"), params)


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


def load_sim_fills(conn: Connection, order_id: int) -> list[Any]:
    return list(
        conn.execute(
            text(
                "SELECT * FROM exec.sim_fill WHERE order_id = :oid ORDER BY ts, fill_id"
            ),
            {"oid": order_id},
        ).mappings()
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

