"""F007 simulated portfolio ledger — YAML seed + non-research fills + T+2.

Opening state of session D = portfolio_init.yaml + fills with ts < session_start(D)
(current config_hash), applied in (ts, fill_id) order, then settle lots with
settle_date ≤ D. WORKING reserves that span overnight carry over.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

from undercurrent.common.clock import HCM, session_date_of
from undercurrent.risk.portfolio import (
    PortfolioView,
    SimPortfolioProvider,
)

Side = Literal["BUY", "SELL"]


@dataclass(frozen=True, slots=True)
class FillEvent:
    fill_id: int
    order_id: int
    side: Side
    symbol: str
    ts: datetime
    px: Decimal
    qty: int
    fee_vnd: Decimal
    config_hash: str = ""


@dataclass(frozen=True, slots=True)
class WorkingReserve:
    order_id: int
    side: Side
    symbol: str
    cash_vnd: Decimal = Decimal(0)
    qty: int = 0


def session_start(session_date: date) -> datetime:
    """HCM midnight of ``session_date`` — boundary for prior-day fills."""
    return datetime(session_date.year, session_date.month, session_date.day, tzinfo=HCM)


def _filter_fills(
    fills: Sequence[FillEvent],
    *,
    config_hash: str,
    before: datetime | None = None,
    until: datetime | None = None,
) -> list[FillEvent]:
    out: list[FillEvent] = []
    for f in fills:
        if config_hash and f.config_hash and f.config_hash != config_hash:
            continue
        if before is not None and not (f.ts < before):
            continue
        if until is not None and not (f.ts <= until):
            continue
        out.append(f)
    out.sort(key=lambda x: (x.ts, x.fill_id))
    return out


def _apply_fills(
    port: SimPortfolioProvider,
    fills: Sequence[FillEvent],
) -> None:
    for f in fills:
        notional = f.px * Decimal(f.qty)
        if f.side == "BUY":
            port.on_fill_buy(
                order_id=f.order_id,
                symbol=f.symbol,
                qty=f.qty,
                notional=notional,
                fee=f.fee_vnd,
                reserve_remaining=Decimal(0),
                trade_ts=f.ts,
            )
        else:
            port.on_fill_sell(
                order_id=f.order_id,
                symbol=f.symbol,
                qty=f.qty,
                notional=notional,
                fee_and_tax=f.fee_vnd,
                reserve_remaining=0,
                trade_ts=f.ts,
            )


def _apply_working_reserves(port: SimPortfolioProvider, reserves: Sequence[WorkingReserve]) -> None:
    for r in reserves:
        if r.side == "BUY" and (r.cash_vnd > 0 or r.qty > 0):
            port.reserve_buy(r.order_id, r.cash_vnd, symbol=r.symbol, qty=r.qty)
        elif r.side == "SELL" and r.qty > 0:
            port.reserve_sell(r.order_id, r.symbol, r.qty)


def rebuild_opening(
    *,
    init_path: Path | str,
    fills: Sequence[FillEvent],
    working_reserves: Sequence[WorkingReserve],
    session_date: date,
    config_hash: str,
) -> PortfolioView:
    """Opening portfolio for session ``session_date`` (after overnight T+2)."""
    port = SimPortfolioProvider(init_path)
    port.load()
    prior = _filter_fills(fills, config_hash=config_hash, before=session_start(session_date))
    _apply_fills(port, prior)
    port.settle_as_of(session_date)
    _apply_working_reserves(port, working_reserves)
    view = port.get()
    assert view is not None
    return view


def open_portfolio_as_of(
    *,
    init_path: Path | str,
    fills: Sequence[FillEvent],
    working_reserves: Sequence[WorkingReserve],
    as_of: datetime,
    config_hash: str,
) -> PortfolioView:
    """Point-in-time ledger for F006: fills with ts ≤ as_of, settle as of session_date(as_of)."""
    port = SimPortfolioProvider(init_path)
    port.load()
    prior = _filter_fills(fills, config_hash=config_hash, until=as_of)
    _apply_fills(port, prior)
    port.settle_as_of(session_date_of(as_of))
    # Only reserves for orders that could still be open at as_of (caller filters)
    _apply_working_reserves(port, working_reserves)
    view = port.get()
    assert view is not None
    return view


def view_to_provider(view: PortfolioView, *, init_path: Path | str) -> SimPortfolioProvider:
    """Materialize a PortfolioView into a mutable SimPortfolioProvider."""
    p = SimPortfolioProvider(init_path)
    p.load_from_view(view)
    return p


def stale_session_dates_after(
    *,
    session_date: date,
    known_dates: Sequence[date],
) -> list[date]:
    """Dates > D that become stale when D is replayed."""
    return sorted({d for d in known_dates if d > session_date})


def format_stale_replay_warning(stale: Sequence[date]) -> str | None:
    if not stale:
        return None
    joined = ", ".join(d.isoformat() for d in stale)
    return f"replay later dates: {joined}"


def load_provider_for_session(
    conn: Any,
    *,
    session_date: date,
    config_hash: str,
    init_path: Path | str,
    portfolio_id: int | None = None,
    as_of: datetime | None = None,
) -> SimPortfolioProvider:
    """Rebuild SimPortfolioProvider from YAML + DB ledger (opening or as_of)."""
    from undercurrent.store import repositories as repos

    init = Path(init_path)
    if as_of is not None:
        rows = repos.load_ledger_fills(
            conn,
            config_hash=config_hash,
            until=as_of,
            portfolio_id=portfolio_id,
        )
        from undercurrent.common.clock import session_date_of
        from undercurrent.execution.replay_semantics import should_carry_overnight

        sess = session_date_of(as_of)
        wr_rows = [
            r
            for r in repos.load_working_reserves_before(
                conn, before=as_of, portfolio_id=portfolio_id
            )
            if should_carry_overnight(r, session_date=sess)
        ]
        view = open_portfolio_as_of(
            init_path=init,
            fills=fills_from_db_rows(rows),
            working_reserves=working_reserves_from_db_rows(wr_rows),
            as_of=as_of,
            config_hash=config_hash,
        )
    else:
        start = session_start(session_date)
        rows = repos.load_ledger_fills(
            conn,
            config_hash=config_hash,
            before=start,
            portfolio_id=portfolio_id,
        )
        from undercurrent.execution.replay_semantics import should_carry_overnight

        wr_rows = [
            r
            for r in repos.load_working_reserves_before(
                conn, before=start, portfolio_id=portfolio_id
            )
            if should_carry_overnight(r, session_date=session_date)
        ]
        view = rebuild_opening(
            init_path=init,
            fills=fills_from_db_rows(rows),
            working_reserves=working_reserves_from_db_rows(wr_rows),
            session_date=session_date,
            config_hash=config_hash,
        )
    return view_to_provider(view, init_path=init)


def fills_from_db_rows(rows: Sequence[Any]) -> list[FillEvent]:
    """Map joined sim_fill+sim_order rows → FillEvent."""
    out: list[FillEvent] = []
    for r in rows:
        out.append(
            FillEvent(
                fill_id=int(r["fill_id"]),
                order_id=int(r["order_id"]),
                side=str(r["side"]).upper(),  # type: ignore[arg-type]
                symbol=str(r["symbol"]),
                ts=r["ts"],
                px=Decimal(str(r["px"])),
                qty=int(r["qty"]),
                fee_vnd=Decimal(str(r["fee_vnd"])),
                config_hash=str(r.get("config_hash") or ""),
            )
        )
    return out


def working_reserves_from_db_rows(rows: Sequence[Any]) -> list[WorkingReserve]:
    out: list[WorkingReserve] = []
    for r in rows:
        side = str(r["side"]).upper()
        out.append(
            WorkingReserve(
                order_id=int(r["order_id"]),
                side=side,  # type: ignore[arg-type]
                symbol=str(r["symbol"]),
                cash_vnd=Decimal(str(r.get("reserve_cash_vnd") or 0)),
                qty=int(r.get("reserve_qty") or 0),
            )
        )
    return out


def resolve_portfolio_as_of(
    conn: Any,
    *,
    portfolio_code: str,
    as_of: datetime,
    config_hash: str,
    init_path: Path | str,
) -> tuple[PortfolioView | None, int | None]:
    """Ledger portfolio for pretrade/gate: YAML seed + fills ≤ as_of + working reserves."""
    from sqlalchemy import text

    from undercurrent.risk.portfolio import YamlDemoPortfolioProvider

    row = conn.execute(
        text("SELECT portfolio_id FROM risk.portfolio WHERE code = :c"),
        {"c": portfolio_code},
    ).mappings().first()
    if row is None:
        # Fall back to static YAML when DB portfolio row missing (unit/demo)
        return YamlDemoPortfolioProvider(init_path).get(), None
    pid = int(row["portfolio_id"])
    provider = load_provider_for_session(
        conn,
        session_date=session_date_of(as_of),
        config_hash=config_hash,
        init_path=init_path,
        portfolio_id=pid,
        as_of=as_of,
    )
    return provider.get(), pid


__all__ = [
    "FillEvent",
    "WorkingReserve",
    "fills_from_db_rows",
    "format_stale_replay_warning",
    "load_provider_for_session",
    "resolve_portfolio_as_of",
    "open_portfolio_as_of",
    "rebuild_opening",
    "session_start",
    "stale_session_dates_after",
    "view_to_provider",
    "working_reserves_from_db_rows",
]
