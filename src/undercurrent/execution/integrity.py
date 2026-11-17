"""Load F005 integrity context at as_of from the latest engine run (FORMULAS §C6a)."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from sqlalchemy.engine import Connection

from undercurrent.execution.pretrade import IntegrityContext
from undercurrent.store import repositories as repos


def active_engine_config_hash(*, repo_root: str | None = None) -> str:
    """Same config_hash the engine uses (analytics.yaml + market_rules.yaml)."""
    from pathlib import Path

    from undercurrent.engine.run_id import config_hash

    root = Path(repo_root) if repo_root else Path.cwd()
    return config_hash(root / "configs" / "analytics.yaml", root / "configs" / "market_rules.yaml")


def load_integrity_context(
    conn: Connection,
    *,
    symbol: str,
    side: Literal["BUY", "SELL"],
    as_of: datetime,
    session_date: date | str,
    config_hash: str | None = None,
    window_sec: int = 300,
) -> IntegrityContext:
    """Attach F005 pulls/trap/thin/τ for the consumed side at as_of.

    Uses the **latest** ENGINE_RUN audit row for ``session_date`` with the
    active ``config_hash``. If no such run exists → ``available=False``
    (caller sets ``INTEGRITY_UNAVAILABLE``). Never invents silent zeros as OK.
    """
    ch = config_hash or active_engine_config_hash()
    d = session_date.isoformat() if isinstance(session_date, date) else str(session_date)
    run = repos.latest_f005_engine_run(conn, session_date=d, config_hash=ch)
    if run is None:
        return IntegrityContext(available=False)

    consumed = "ASK" if side.upper() == "BUY" else "BID"
    pulls = repos.fetch_pulls_on_side(
        conn,
        symbol=symbol.upper(),
        side=consumed,
        as_of=as_of,
        config_hash=run["config_hash"],
        run_id=run["run_id"],
        window_sec=window_sec,
    )
    pulled_qty = 0
    pulled_vnd = Decimal(0)
    for p in pulls:
        q = int(p.get("qty") or 0)
        px = p.get("price")
        pulled_qty += q
        if px is not None and q:
            pulled_vnd += Decimal(str(px)) * q

    trap = repos.fetch_active_trap(
        conn,
        symbol=symbol.upper(),
        side=consumed,
        as_of=as_of,
        session_date=d,
        config_hash=run["config_hash"],
    )
    thin, tau = repos.fetch_thin_and_tau(
        conn,
        symbol=symbol.upper(),
        side=consumed,
        as_of=as_of,
        session_date=d,
        config_hash=run["config_hash"],
    )
    return IntegrityContext(
        available=True,
        visible_depth_unreliable=bool(pulls),
        pulled_qty=pulled_qty,
        pulled_vnd=pulled_vnd,
        thin_book=thin,
        active_liquidity_trap=trap,
        median_tau_lb=tau,
    )


def with_unavailable(ctx: IntegrityContext) -> IntegrityContext:
    """Helper for tests."""
    return replace(ctx, available=False)
