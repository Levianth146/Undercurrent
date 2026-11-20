"""Market strip — index last/change, breadth, optional basis, 1-day sparkline."""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.engine import Connection

from undercurrent.api.deps import db_conn
from undercurrent.api.envelope import wrap
from undercurrent.api.json_fmt import normalize_tree

router = APIRouter(tags=["market"])
HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def _spark(
    conn: Connection, *, session_date: date, symbol: str, at: datetime | None
) -> list[float]:
    """Downsample index values across the session to ≤48 points."""
    params: dict[str, Any] = {"d": session_date, "s": symbol}
    extra = ""
    if at is not None:
        params["at"] = at
        extra = "AND exchange_ts <= CAST(:at AS timestamptz)"
    rows = conn.execute(
        text(
            f"""
            SELECT exchange_ts, index_value
            FROM mkt.index_snapshot
            WHERE session_date = :d AND symbol = :s
              {extra}
            ORDER BY exchange_ts
            """
        ),
        params,
    ).mappings().all()
    vals = [float(r["index_value"]) for r in rows if r["index_value"] is not None]
    if len(vals) <= 48:
        return vals
    step = max(1, len(vals) // 48)
    return vals[::step][:48]


def _asof_row(
    conn: Connection, *, session_date: date, symbol: str, at: datetime | None
) -> dict[str, Any] | None:
    params: dict[str, Any] = {"d": session_date, "s": symbol}
    extra = ""
    if at is not None:
        params["at"] = at
        extra = "AND exchange_ts <= CAST(:at AS timestamptz)"
    row = conn.execute(
        text(
            f"""
            SELECT exchange_ts, index_value, change_pct, advances, declines, unchanged
            FROM mkt.index_snapshot
            WHERE session_date = :d AND symbol = :s
              {extra}
            ORDER BY exchange_ts DESC
            LIMIT 1
            """
        ),
        params,
    ).mappings().first()
    return dict(row) if row else None


@router.get("/market/{session_date}")
def market_strip(
    session_date: date,
    conn: Annotated[Connection, Depends(db_conn)],
    at: Annotated[str | None, Query(description="HH:MM Asia/Ho_Chi_Minh")] = None,
) -> dict[str, Any]:
    at_ts: datetime | None = None
    if at:
        hh, mm = at.split(":")
        at_ts = datetime(
            session_date.year,
            session_date.month,
            session_date.day,
            int(hh),
            int(mm),
            tzinfo=HCM,
        )
    chips: list[dict[str, Any]] = []
    last_ts = None
    for sym in ("VNINDEX", "VN30"):
        row = _asof_row(conn, session_date=session_date, symbol=sym, at=at_ts)
        spark = _spark(conn, session_date=session_date, symbol=sym, at=at_ts)
        if row:
            last_ts = row.get("exchange_ts") or last_ts
            chips.append(
                {
                    "symbol": sym,
                    "last": row.get("index_value"),
                    "change_pct": row.get("change_pct"),
                    "spark": spark,
                    "advances": row.get("advances"),
                    "declines": row.get("declines"),
                    "unchanged": row.get("unchanged"),
                }
            )
        else:
            chips.append(
                {
                    "symbol": sym,
                    "last": None,
                    "change_pct": None,
                    "spark": spark,
                    "advances": None,
                    "declines": None,
                    "unchanged": None,
                }
            )
    # Basis VN30F1M − VN30: no futures series in sample → explicit no-data chip
    chips.append(
        {
            "symbol": "VN30F1M",
            "last": None,
            "change_pct": None,
            "spark": [],
            "basis_pts": None,
            "basis_bps": None,
            "note": "NO_DATA",
        }
    )
    # Breadth from VNINDEX asof
    vn = next((c for c in chips if c["symbol"] == "VNINDEX"), {})
    breadth = {
        "advances": vn.get("advances"),
        "declines": vn.get("declines"),
        "unchanged": vn.get("unchanged"),
    }
    quality: str = "OK" if any(c.get("last") is not None for c in chips) else "NO_DATA"
    return wrap(
        normalize_tree({"as_of_slot": at, "chips": chips, "breadth": breadth}),
        data_as_of=last_ts,
        mode="REPLAY",
        source="NEO",
        quality="OK" if quality == "OK" else "NO_DATA",
    )
