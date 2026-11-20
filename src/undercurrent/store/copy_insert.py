"""psycopg3 COPY (binary) into temp table + INSERT … ON CONFLICT DO NOTHING."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from sqlalchemy.engine import Connection

from undercurrent.normalize.models import (
    ForeignSnapshot,
    FutureSnapshot,
    IndexSnapshot,
    QuoteSnapshot,
)


def _copy_upsert(
    conn: Connection,
    *,
    temp_name: str,
    create_temp_sql: str,
    columns: list[str],
    rows: Sequence[tuple[Any, ...]],
    insert_select_sql: str,
    pg_types: list[str],
) -> int:
    if not rows:
        return 0
    if len(pg_types) != len(columns):
        msg = f"pg_types length {len(pg_types)} != columns {len(columns)}"
        raise ValueError(msg)
    raw = conn.connection.driver_connection
    if raw is None:
        raise RuntimeError("no driver connection for COPY")
    with raw.cursor() as cur:
        cur.execute(create_temp_sql)
        col_list = ", ".join(columns)
        with cur.copy(
            f"COPY {temp_name} ({col_list}) FROM STDIN (FORMAT BINARY)"
        ) as copy:
            copy.set_types(pg_types)
            for row in rows:
                copy.write_row(row)
        cur.execute(insert_select_sql)
        n = cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
        cur.execute(f"DROP TABLE IF EXISTS {temp_name}")
        return int(n)


def insert_quotes_copy(conn: Connection, rows: Sequence[QuoteSnapshot]) -> int:
    if not rows:
        return 0
    cols = [
        "exchange_ts",
        "symbol",
        "provider",
        "recv_ts",
        "session_date",
        "phase",
        "ts_source",
        "payload_hash",
        "bronze_ref",
        "last_px",
        "last_vol",
        "cum_vol",
        "cum_val",
        "open_px",
        "high_px",
        "low_px",
        "ref_px",
        "ceil_px",
        "floor_px",
        "bid_px_1",
        "bid_qty_1",
        "bid_px_2",
        "bid_qty_2",
        "bid_px_3",
        "bid_qty_3",
        "ask_px_1",
        "ask_qty_1",
        "ask_px_2",
        "ask_qty_2",
        "ask_px_3",
        "ask_qty_3",
        "quality_flags",
    ]
    tuples = [
        (
            r.exchange_ts,
            r.symbol,
            r.provider,
            r.recv_ts,
            r.session_date,
            r.phase,
            r.ts_source,
            r.payload_hash,
            r.bronze_ref,
            r.last_px,
            r.last_vol,
            r.cum_vol,
            r.cum_val,
            r.open_px,
            r.high_px,
            r.low_px,
            r.ref_px,
            r.ceil_px,
            r.floor_px,
            r.bid_px_1,
            r.bid_qty_1,
            r.bid_px_2,
            r.bid_qty_2,
            r.bid_px_3,
            r.bid_qty_3,
            r.ask_px_1,
            r.ask_qty_1,
            r.ask_px_2,
            r.ask_qty_2,
            r.ask_px_3,
            r.ask_qty_3,
            r.quality_flags,
        )
        for r in rows
    ]
    create = """
    CREATE TEMP TABLE tmp_quote_snap (
      exchange_ts TIMESTAMPTZ, symbol TEXT, provider TEXT, recv_ts TIMESTAMPTZ,
      session_date DATE, phase TEXT, ts_source TEXT, payload_hash BYTEA,
      bronze_ref TEXT, last_px NUMERIC, last_vol BIGINT, cum_vol BIGINT, cum_val NUMERIC,
      open_px NUMERIC, high_px NUMERIC, low_px NUMERIC, ref_px NUMERIC,
      ceil_px NUMERIC, floor_px NUMERIC,
      bid_px_1 NUMERIC, bid_qty_1 BIGINT, bid_px_2 NUMERIC, bid_qty_2 BIGINT,
      bid_px_3 NUMERIC, bid_qty_3 BIGINT,
      ask_px_1 NUMERIC, ask_qty_1 BIGINT, ask_px_2 NUMERIC, ask_qty_2 BIGINT,
      ask_px_3 NUMERIC, ask_qty_3 BIGINT,
      quality_flags TEXT[]
    ) ON COMMIT DROP
    """
    insert = """
    INSERT INTO mkt.quote_snapshot (
      exchange_ts, symbol, provider, recv_ts, session_date, phase, ts_source,
      payload_hash, bronze_ref, last_px, last_vol, cum_vol, cum_val,
      open_px, high_px, low_px, ref_px, ceil_px, floor_px,
      bid_px_1, bid_qty_1, bid_px_2, bid_qty_2, bid_px_3, bid_qty_3,
      ask_px_1, ask_qty_1, ask_px_2, ask_qty_2, ask_px_3, ask_qty_3,
      quality_flags
    )
    SELECT * FROM tmp_quote_snap
    ON CONFLICT (provider, symbol, exchange_ts, payload_hash) DO NOTHING
    """
    pg_types = [
        "timestamptz",
        "text",
        "text",
        "timestamptz",
        "date",
        "text",
        "text",
        "bytea",
        "text",
        "numeric",
        "int8",
        "int8",
        "numeric",
        "numeric",
        "numeric",
        "numeric",
        "numeric",
        "numeric",
        "numeric",
        "numeric",
        "int8",
        "numeric",
        "int8",
        "numeric",
        "int8",
        "numeric",
        "int8",
        "numeric",
        "int8",
        "numeric",
        "int8",
        "text[]",
    ]
    return _copy_upsert(
        conn,
        temp_name="tmp_quote_snap",
        create_temp_sql=create,
        columns=cols,
        rows=tuples,
        insert_select_sql=insert,
        pg_types=pg_types,
    )


def insert_foreign_copy(conn: Connection, rows: Sequence[ForeignSnapshot]) -> int:
    if not rows:
        return 0
    cols = [
        "exchange_ts",
        "symbol",
        "provider",
        "recv_ts",
        "session_date",
        "ts_source",
        "payload_hash",
        "bronze_ref",
        "cum_buy_vol",
        "cum_sell_vol",
        "cum_buy_val",
        "cum_sell_val",
        "room_remaining",
        "room_total",
        "quality_flags",
    ]
    tuples = [
        (
            r.exchange_ts,
            r.symbol,
            r.provider,
            r.recv_ts,
            r.session_date,
            r.ts_source,
            r.payload_hash,
            r.bronze_ref,
            r.cum_buy_vol,
            r.cum_sell_vol,
            r.cum_buy_val,
            r.cum_sell_val,
            r.room_remaining,
            r.room_total,
            r.quality_flags,
        )
        for r in rows
    ]
    create = """
    CREATE TEMP TABLE tmp_foreign_snap (
      exchange_ts TIMESTAMPTZ, symbol TEXT, provider TEXT, recv_ts TIMESTAMPTZ,
      session_date DATE, ts_source TEXT, payload_hash BYTEA, bronze_ref TEXT,
      cum_buy_vol BIGINT, cum_sell_vol BIGINT, cum_buy_val NUMERIC, cum_sell_val NUMERIC,
      room_remaining BIGINT, room_total BIGINT, quality_flags TEXT[]
    ) ON COMMIT DROP
    """
    insert = """
    INSERT INTO flow.foreign_snapshot (
      exchange_ts, symbol, provider, recv_ts, session_date, ts_source,
      payload_hash, bronze_ref, cum_buy_vol, cum_sell_vol, cum_buy_val, cum_sell_val,
      room_remaining, room_total, quality_flags
    )
    SELECT * FROM tmp_foreign_snap
    ON CONFLICT (provider, symbol, exchange_ts, payload_hash) DO NOTHING
    """
    pg_types = [
        "timestamptz",
        "text",
        "text",
        "timestamptz",
        "date",
        "text",
        "bytea",
        "text",
        "int8",
        "int8",
        "numeric",
        "numeric",
        "int8",
        "int8",
        "text[]",
    ]
    return _copy_upsert(
        conn,
        temp_name="tmp_foreign_snap",
        create_temp_sql=create,
        columns=cols,
        rows=tuples,
        insert_select_sql=insert,
        pg_types=pg_types,
    )


def insert_index_copy(conn: Connection, rows: Sequence[IndexSnapshot]) -> int:
    if not rows:
        return 0
    cols = [
        "exchange_ts",
        "symbol",
        "provider",
        "recv_ts",
        "session_date",
        "ts_source",
        "payload_hash",
        "bronze_ref",
        "index_value",
        "change_pct",
        "cum_vol",
        "cum_val",
        "advances",
        "declines",
        "unchanged",
        "ceilings",
        "floors",
        "session_state",
        "quality_flags",
    ]
    tuples = [
        (
            r.exchange_ts,
            r.symbol,
            r.provider,
            r.recv_ts,
            r.session_date,
            r.ts_source,
            r.payload_hash,
            r.bronze_ref,
            r.index_value,
            r.change_pct,
            r.cum_vol,
            r.cum_val,
            r.advances,
            r.declines,
            r.unchanged,
            r.ceilings,
            r.floors,
            r.session_state,
            r.quality_flags,
        )
        for r in rows
    ]
    create = """
    CREATE TEMP TABLE tmp_index_snap (
      exchange_ts TIMESTAMPTZ, symbol TEXT, provider TEXT, recv_ts TIMESTAMPTZ,
      session_date DATE, ts_source TEXT, payload_hash BYTEA, bronze_ref TEXT,
      index_value NUMERIC, change_pct NUMERIC, cum_vol BIGINT, cum_val NUMERIC,
      advances INT, declines INT, unchanged INT, ceilings INT, floors INT,
      session_state TEXT, quality_flags TEXT[]
    ) ON COMMIT DROP
    """
    insert = """
    INSERT INTO mkt.index_snapshot (
      exchange_ts, symbol, provider, recv_ts, session_date, ts_source,
      payload_hash, bronze_ref, index_value, change_pct, cum_vol, cum_val,
      advances, declines, unchanged, ceilings, floors, session_state, quality_flags
    )
    SELECT * FROM tmp_index_snap
    ON CONFLICT (provider, symbol, exchange_ts, payload_hash) DO NOTHING
    """
    pg_types = [
        "timestamptz",
        "text",
        "text",
        "timestamptz",
        "date",
        "text",
        "bytea",
        "text",
        "numeric",
        "numeric",
        "int8",
        "numeric",
        "int4",
        "int4",
        "int4",
        "int4",
        "int4",
        "text",
        "text[]",
    ]
    return _copy_upsert(
        conn,
        temp_name="tmp_index_snap",
        create_temp_sql=create,
        columns=cols,
        rows=tuples,
        insert_select_sql=insert,
        pg_types=pg_types,
    )


def insert_futures_copy(conn: Connection, rows: Sequence[FutureSnapshot]) -> int:
    if not rows:
        return 0
    cols = [
        "exchange_ts",
        "symbol",
        "provider",
        "recv_ts",
        "session_date",
        "ts_source",
        "payload_hash",
        "bronze_ref",
        "underlying",
        "last_px",
        "cum_vol",
        "cum_val",
        "open_interest",
        "bid_px_1",
        "bid_qty_1",
        "ask_px_1",
        "ask_qty_1",
        "quality_flags",
    ]
    tuples = [
        (
            r.exchange_ts,
            r.symbol,
            r.provider,
            r.recv_ts,
            r.session_date,
            r.ts_source,
            r.payload_hash,
            r.bronze_ref,
            r.underlying,
            r.last_px,
            r.cum_vol,
            r.cum_val,
            r.open_interest,
            r.bid_px_1,
            r.bid_qty_1,
            r.ask_px_1,
            r.ask_qty_1,
            r.quality_flags,
        )
        for r in rows
    ]
    create = """
    CREATE TEMP TABLE tmp_future_snap (
      exchange_ts TIMESTAMPTZ, symbol TEXT, provider TEXT, recv_ts TIMESTAMPTZ,
      session_date DATE, ts_source TEXT, payload_hash BYTEA, bronze_ref TEXT,
      underlying TEXT, last_px NUMERIC, cum_vol BIGINT, cum_val NUMERIC,
      open_interest BIGINT, bid_px_1 NUMERIC, bid_qty_1 BIGINT,
      ask_px_1 NUMERIC, ask_qty_1 BIGINT, quality_flags TEXT[]
    ) ON COMMIT DROP
    """
    insert = """
    INSERT INTO deriv.future_snapshot (
      exchange_ts, symbol, provider, recv_ts, session_date, ts_source,
      payload_hash, bronze_ref, underlying, last_px, cum_vol, cum_val, open_interest,
      bid_px_1, bid_qty_1, ask_px_1, ask_qty_1, quality_flags
    )
    SELECT * FROM tmp_future_snap
    ON CONFLICT (provider, symbol, exchange_ts, payload_hash) DO NOTHING
    """
    pg_types = [
        "timestamptz",
        "text",
        "text",
        "timestamptz",
        "date",
        "text",
        "bytea",
        "text",
        "text",
        "numeric",
        "int8",
        "numeric",
        "int8",
        "numeric",
        "int8",
        "numeric",
        "int8",
        "text[]",
    ]
    return _copy_upsert(
        conn,
        temp_name="tmp_future_snap",
        create_temp_sql=create,
        columns=cols,
        rows=tuples,
        insert_select_sql=insert,
        pg_types=pg_types,
    )


def _copy_insert(
    conn: Connection,
    *,
    temp_name: str,
    create_temp_sql: str,
    columns: list[str],
    rows: Sequence[tuple[Any, ...]],
    insert_select_sql: str,
    pg_types: list[str],
) -> int:
    """COPY into TEMP then INSERT…SELECT (caller already deleted the target slice)."""
    if not rows:
        return 0
    if len(pg_types) != len(columns):
        msg = f"pg_types length {len(pg_types)} != columns {len(columns)}"
        raise ValueError(msg)
    raw = conn.connection.driver_connection
    if raw is None:
        raise RuntimeError("no driver connection for COPY")
    with raw.cursor() as cur:
        cur.execute(create_temp_sql)
        col_list = ", ".join(columns)
        with cur.copy(
            f"COPY {temp_name} ({col_list}) FROM STDIN (FORMAT BINARY)"
        ) as copy:
            copy.set_types(pg_types)
            for row in rows:
                copy.write_row(row)
        cur.execute(insert_select_sql)
        n = cur.rowcount if cur.rowcount and cur.rowcount > 0 else len(rows)
        cur.execute(f"DROP TABLE IF EXISTS {temp_name}")
        return int(n)


def _as_float(v: Any) -> float | None:
    if v is None:
        return None
    return float(v)


def _as_int(v: Any) -> int | None:
    if v is None:
        return None
    return int(v)


def copy_analytics_bars(conn: Connection, rows: Sequence[dict[str, Any]]) -> int:
    if not rows:
        return 0
    cols = [
        "bar_end",
        "symbol",
        "bar_sec",
        "session_date",
        "slot",
        "config_hash",
        "last_px",
        "mid_px",
        "vol",
        "val",
        "f_buy_val",
        "f_sell_val",
        "spread_ticks_twa",
        "depth_bid_vnd_twa",
        "depth_ask_vnd_twa",
        "obi_twa",
        "wobi_twa",
        "ofi",
        "cancel_bid",
        "cancel_ask",
        "exec_bid",
        "exec_ask",
        "open_interest",
        "n_snapshots",
        "quality_flags",
    ]
    # Use float8 for all numeric bar measures — avoids NumericBinaryDumper vs float.
    pg_types = [
        "timestamptz",
        "text",
        "int4",
        "date",
        "int4",
        "text",
        "float8",
        "float8",
        "int8",
        "float8",
        "float8",
        "float8",
        "float8",
        "float8",
        "float8",
        "float8",
        "float8",
        "float8",
        "int8",
        "int8",
        "int8",
        "int8",
        "int8",
        "int4",
        "text[]",
    ]
    float_cols = {
        "last_px",
        "mid_px",
        "val",
        "f_buy_val",
        "f_sell_val",
        "spread_ticks_twa",
        "depth_bid_vnd_twa",
        "depth_ask_vnd_twa",
        "obi_twa",
        "wobi_twa",
        "ofi",
    }
    int_cols = {
        "bar_sec",
        "slot",
        "vol",
        "cancel_bid",
        "cancel_ask",
        "exec_bid",
        "exec_ask",
        "open_interest",
        "n_snapshots",
    }
    tuples = []
    for r in rows:
        qf = r.get("quality_flags") or []
        if isinstance(qf, str):
            qf = [qf]
        row_vals: list[Any] = []
        for c in cols:
            if c == "quality_flags":
                row_vals.append(list(qf))
            elif c in float_cols:
                row_vals.append(_as_float(r.get(c)))
            elif c in int_cols:
                row_vals.append(_as_int(r.get(c)))
            else:
                row_vals.append(r.get(c))
        tuples.append(tuple(row_vals))
    create = """
    CREATE TEMP TABLE tmp_bar (
      bar_end timestamptz, symbol text, bar_sec int, session_date date, slot int,
      config_hash text, last_px float8, mid_px float8, vol int8, val float8,
      f_buy_val float8, f_sell_val float8, spread_ticks_twa float8,
      depth_bid_vnd_twa float8, depth_ask_vnd_twa float8, obi_twa float8,
      wobi_twa float8, ofi float8, cancel_bid int8, cancel_ask int8,
      exec_bid int8, exec_ask int8, open_interest int8, n_snapshots int,
      quality_flags text[]
    ) ON COMMIT DROP
    """
    insert = f"""
    INSERT INTO analytics.bar ({", ".join(cols)})
    SELECT {", ".join(cols)} FROM tmp_bar
    """
    return _copy_insert(
        conn,
        temp_name="tmp_bar",
        create_temp_sql=create,
        columns=cols,
        rows=tuples,
        insert_select_sql=insert,
        pg_types=pg_types,
    )


def copy_analytics_metrics(conn: Connection, rows: Sequence[dict[str, Any]]) -> int:
    if not rows:
        return 0
    import json as _json

    cols = ["ts", "symbol", "name", "value", "session_date", "details", "config_hash"]
    pg_types = ["timestamptz", "text", "text", "float8", "date", "jsonb", "text"]
    tuples = []
    for r in rows:
        details = r.get("details")
        if details is not None and not isinstance(details, str):
            details = _json.dumps(details)
        tuples.append(
            (
                r["ts"],
                r["symbol"],
                r["name"],
                float(r["value"]) if r.get("value") is not None else None,
                r["session_date"],
                details,
                r["config_hash"],
            )
        )
    create = """
    CREATE TEMP TABLE tmp_metric (
      ts timestamptz, symbol text, name text, value float8,
      session_date date, details jsonb, config_hash text
    ) ON COMMIT DROP
    """
    insert = f"""
    INSERT INTO analytics.metric ({", ".join(cols)})
    SELECT {", ".join(cols)} FROM tmp_metric
    """
    return _copy_insert(
        conn,
        temp_name="tmp_metric",
        create_temp_sql=create,
        columns=cols,
        rows=tuples,
        insert_select_sql=insert,
        pg_types=pg_types,
    )


def copy_book_events(conn: Connection, rows: Sequence[dict[str, Any]]) -> int:
    if not rows:
        return 0
    import json as _json

    cols = [
        "ts",
        "symbol",
        "kind",
        "side",
        "price",
        "qty",
        "details",
        "session_date",
        "config_hash",
        "run_id",
    ]
    pg_types = [
        "timestamptz",
        "text",
        "text",
        "text",
        "float8",
        "int8",
        "jsonb",
        "date",
        "text",
        "text",
    ]
    tuples = []
    for r in rows:
        details = r.get("details")
        # Binary COPY jsonb: pass a Python dict/list. A JSON *string* is stored
        # as a jsonb string (double-encoded). Parse dumps back to object.
        if isinstance(details, str):
            try:
                details = _json.loads(details)
            except _json.JSONDecodeError:
                details = {"raw": details}
        tuples.append(
            (
                r["ts"],
                r["symbol"],
                r["kind"],
                r.get("side"),
                _as_float(r.get("price")),
                _as_int(r.get("qty")),
                details,
                r["session_date"],
                r["config_hash"],
                r["run_id"],
            )
        )
    create = """
    CREATE TEMP TABLE tmp_book_event (
      ts timestamptz, symbol text, kind text, side text, price float8, qty int8,
      details jsonb, session_date date, config_hash text, run_id text
    ) ON COMMIT DROP
    """
    insert = f"""
    INSERT INTO analytics.book_event ({", ".join(cols)})
    SELECT {", ".join(cols)} FROM tmp_book_event
    """
    return _copy_insert(
        conn,
        temp_name="tmp_book_event",
        create_temp_sql=create,
        columns=cols,
        rows=tuples,
        insert_select_sql=insert,
        pg_types=pg_types,
    )


# Prefer COPY; fall back to executemany path on any driver issue.
def _with_fallback(
    copy_fn: Callable[[Connection, Sequence[Any]], int],
    legacy_fn: Callable[[Connection, Sequence[Any]], int],
    conn: Connection,
    rows: Sequence[Any],
) -> int:
    if not rows:
        return 0
    try:
        return copy_fn(conn, rows)
    except Exception:  # noqa: BLE001
        return legacy_fn(conn, rows)
