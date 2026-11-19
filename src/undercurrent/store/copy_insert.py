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
