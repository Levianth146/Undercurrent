"""Point-in-time holding marks for FORMULAS §C6 / §R (last/mid per symbol)."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection


def load_holding_marks(
    conn: Connection,
    *,
    symbols: Iterable[str],
    as_of: datetime,
    session_date: date | None = None,
) -> dict[str, Decimal]:
    """Last/mid mark ≤ as_of for each symbol (quote_snapshot, else daily_bar close)."""
    sess = session_date or as_of.date()
    out: dict[str, Decimal] = {}
    for raw in symbols:
        sym = str(raw).upper()
        if not sym or sym in out:
            continue
        px = _mark_one(conn, symbol=sym, as_of=as_of, session_date=sess)
        if px is not None:
            out[sym] = px
    return out


def _mark_one(
    conn: Connection,
    *,
    symbol: str,
    as_of: datetime,
    session_date: date,
) -> Decimal | None:
    row: Any = conn.execute(
        text(
            """
            SELECT COALESCE(
                     last_px,
                     CASE WHEN bid_px_1 IS NOT NULL AND ask_px_1 IS NOT NULL
                          THEN (bid_px_1 + ask_px_1) / 2 END,
                     ref_px
                   ) AS px
            FROM mkt.quote_snapshot
            WHERE session_date = :d AND symbol = :s
              AND exchange_ts <= :as_of
              AND COALESCE(last_px, bid_px_1, ref_px) IS NOT NULL
            ORDER BY exchange_ts DESC
            LIMIT 1
            """
        ),
        {"d": session_date, "s": symbol, "as_of": as_of},
    ).mappings().first()
    if not row:
        row = conn.execute(
            text(
                """
                SELECT close_px AS px FROM ref.daily_bar
                WHERE symbol = :s AND session_date <= :d
                ORDER BY session_date DESC LIMIT 1
                """
            ),
            {"d": session_date, "s": symbol},
        ).mappings().first()
    if row and row.get("px") is not None:
        return Decimal(str(row["px"]))
    return None
