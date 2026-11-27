"""GET /v1/symbols, /v1/portfolios, /v1/calendar — reference lists for input controls."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.engine import Connection

from undercurrent.api.deps import db_conn
from undercurrent.api.envelope import wrap
from undercurrent.market_rules.loader import load_market_rules

router = APIRouter(tags=["reference"])


@router.get("/symbols")
def list_symbols(conn: Annotated[Connection, Depends(db_conn)]) -> dict[str, Any]:
    """Universe equities (ref.instrument) — indices and futures excluded."""
    rows = (
        conn.execute(
            text(
                """
            SELECT symbol, exchange, name, lot_size
            FROM ref.instrument
            WHERE instrument_type = 'EQUITY' AND in_universe
            ORDER BY symbol
            """
            )
        )
        .mappings()
        .all()
    )
    items = [dict(r) for r in rows]
    return wrap(
        items,
        data_as_of=None,
        mode="REPLAY",
        source="NEO",
        quality="OK" if items else "NO_DATA",
    )


def is_scratch_portfolio(code: str) -> bool:
    """Test/scratch books by naming convention (``scratch*`` / ``test*``)."""
    return code.lower().startswith(("scratch", "test"))


@router.get("/portfolios")
def list_portfolios(conn: Annotated[Connection, Depends(db_conn)]) -> dict[str, Any]:
    """Sim portfolios offered in the console; scratch books are left out of the list."""
    rows = (
        conn.execute(text("SELECT code, name FROM risk.portfolio ORDER BY code")).mappings().all()
    )
    items = [dict(r) for r in rows if not is_scratch_portfolio(str(r["code"]))]
    return wrap(
        items,
        data_as_of=None,
        mode="REPLAY",
        source="NEO",
        quality="OK" if items else "NO_DATA",
    )


@router.get("/calendar")
def session_calendar(conn: Annotated[Connection, Depends(db_conn)]) -> dict[str, Any]:
    """Sessions with stored data (ops.stage_run) + exchange holidays from market_rules."""
    rows = conn.execute(
        text("SELECT DISTINCT session_date FROM ops.stage_run ORDER BY session_date")
    ).fetchall()
    sessions = [r[0].isoformat() for r in rows]
    holidays = sorted(str(h) for h in (load_market_rules().get("holidays") or []))
    return wrap(
        {"data_sessions": sessions, "holidays": holidays},
        data_as_of=None,
        mode="REPLAY",
        source="NEO",
        quality="OK" if sessions else "NO_DATA",
    )
