"""API POST /v1/pretrade must match CLI for VIC 10B worked example."""

from __future__ import annotations

from decimal import Decimal

import pytest

from undercurrent.bars.baseline import adv20_vnd, sigma_d
from undercurrent.execution.book_freshness import load_session_feed_from_db
from undercurrent.execution.cli import _book_from_db
from undercurrent.execution.impact import build_ev_profile
from undercurrent.execution.integrity import active_engine_config_hash, load_integrity_context
from undercurrent.execution.pretrade import (
    default_paths,
    load_fees,
    load_limits,
    pretrade,
)
from undercurrent.risk.marks import load_holding_marks
from undercurrent.risk.portfolio_ledger import resolve_portfolio_as_of

AS_OF = "2026-11-16T13:04:03.386+07:00"
NOTIONAL = "10000000000"


def _cli_result(conn):
    from datetime import date, datetime

    limits_p, fees_p, port_p = default_paths()
    limits = load_limits(limits_p)
    fees = load_fees(fees_p)
    as_of = datetime.fromisoformat(AS_OF)
    session_d = date(2026, 11, 16)
    eng = active_engine_config_hash()
    port, _ = resolve_portfolio_as_of(
        conn,
        portfolio_code="sim_default",
        as_of=as_of,
        config_hash=eng,
        init_path=port_p,
    )
    adv_f = adv20_vnd(conn, symbol="VIC", asof=session_d)
    sig = sigma_d(conn, symbol="VIC", asof=session_d)
    adv = Decimal(str(adv_f)) if adv_f is not None else None
    feed = load_session_feed_from_db(conn, "2026-11-16", as_of, ["VIC"])
    last_r = feed.last_recv_by_symbol.get("VIC") if feed else None
    book = _book_from_db(conn, "VIC", as_of, last_recv_ts=last_r)
    integ = load_integrity_context(
        conn,
        symbol="VIC",
        side="BUY",
        as_of=as_of,
        session_date=session_d,
        config_hash=eng,
    )
    fh = feed.health_for("VIC") if feed else None
    adv_shares = (
        float(adv / book.asks[0].px) if adv and book and book.asks and book.asks[0].px > 0 else 0.0
    )
    ev = build_ev_profile(
        prior_session_slot_vols={},
        n_prior_sessions=0,
        adv20_shares=adv_shares,
    )
    hold_syms = [h.symbol for h in (port.holdings if port else ())]
    marks = load_holding_marks(
        conn, symbols=[*hold_syms, "VIC"], as_of=as_of, session_date=session_d
    )
    return pretrade(
        symbol="VIC",
        side="BUY",
        notional_vnd=Decimal(NOTIONAL),
        quantity=None,
        limit_px=None,
        rho=None,
        as_of=as_of,
        book=book,
        adv20_vnd=adv,
        sigma_d=sig,
        ev=ev,
        integrity=integ,
        feed_health=fh,
        portfolio=port,
        limits=limits,
        fees=fees,
        portfolio_id="sim_default",
        universe=["VIC"],
        marks=marks,
    )


@pytest.mark.asyncio
async def test_pretrade_api_matches_cli_vic_10b(api_client) -> None:
    from undercurrent.api.deps import get_engine

    eng = get_engine()
    with eng.connect() as conn:
        cli = _cli_result(conn)
    assert cli.Q == 40300
    assert cli.Q_vis == 7500
    assert round(cli.impact_bps[0], 2) == 16.18
    assert round(cli.impact_bps[1], 2) == 30.35
    assert cli.overall == "WARN"

    r = await api_client.post(
        "/v1/pretrade",
        json={
            "symbol": "VIC",
            "side": "BUY",
            "notional": NOTIONAL,
            "as_of": AS_OF,
            "portfolio": "sim_default",
        },
    )
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["Q"] == 40300
    assert data["Q_vis"] == 7500
    assert data["impact_bps"] == [16.18, 30.35]
    assert data["overall"] == "WARN"
    assert data["result_hash"] == cli.result_hash
    check_by = {c["name"]: c for c in data.get("checks") or []}
    # Full F006 gate incl. portfolio checks (same names/severities as CLI)
    for name in (
        "CASH",
        "SELLABLE",
        "RESTRICTED",
        "POST_TRADE_WEIGHT",
        "POST_TRADE_HHI",
        "POST_TRADE_TOP3",
        "LIQUIDITY_DAYS",
        "ORDER_NOTIONAL_MAX",
        "PARTICIPATION_ADV",
        "DATA_QUALITY",
    ):
        assert name in check_by, f"missing check {name}"
    w = check_by["POST_TRADE_WEIGHT"]
    # Correct per-name marks + existing VIC → weight above the old mid-for-all ~21%
    assert float(w["measured"]) > 0.22
    assert w["severity"] in ("WARN", "REJECT")
    for c in cli.checks:
        assert check_by[c.name]["severity"] == c.severity
