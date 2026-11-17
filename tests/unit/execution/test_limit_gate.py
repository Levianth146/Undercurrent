"""FORMULAS §C6 — table-driven checks."""

from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from undercurrent.execution.impact import BookLevel, build_ev_profile
from undercurrent.execution.pretrade import (
    BookSnapshot,
    default_paths,
    load_fees,
    load_limits,
    pretrade,
)
from undercurrent.risk.portfolio import Holding, PortfolioView

HCM = ZoneInfo("Asia/Ho_Chi_Minh")
NAMES = {
    "SELF_CROSS",
    "ORDER_NOTIONAL_MAX",
    "PARTICIPATION_ADV",
    "POST_TRADE_WEIGHT",
    "POST_TRADE_HHI",
    "POST_TRADE_TOP3",
    "LIQUIDITY_DAYS",
    "BAND",
    "LOT",
    "CASH",
    "SELLABLE",
    "RESTRICTED",
    "DATA_QUALITY",
}


def _run(portfolio: PortfolioView | None):
    lp, fp, _ = default_paths()
    limits, fees = load_limits(lp), load_fees(fp)
    ts = datetime(2026, 11, 16, 10, 0, tzinfo=HCM)
    book = BookSnapshot(
        exchange_ts=ts,
        recv_ts=ts,
        phase="CONT_AM",
        bids=(BookLevel(Decimal("100"), 1000),),
        asks=(BookLevel(Decimal("101"), 1000),),
        ceil_px=Decimal("110"),
        floor_px=Decimal("90"),
    )
    return pretrade(
        symbol="VIC",
        side="BUY",
        notional_vnd=Decimal("10000000"),
        as_of=ts,
        book=book,
        adv20_vnd=Decimal("1e12"),
        sigma_d=0.02,
        ev=build_ev_profile(
            prior_session_slot_vols={i: [1e5] for i in range(50)},
            n_prior_sessions=5,
            adv20_shares=1e7,
        ),
        portfolio=portfolio,
        limits=limits,
        fees=fees,
        universe=["VIC"],
    )


def test_all_check_names_present() -> None:
    port = PortfolioView(
        cash_vnd=Decimal("1e15"),
        holdings=(Holding("VIC", 0, 0),),
        restricted=frozenset(),
    )
    r = _run(port)
    assert {c.name for c in r.checks} == NAMES


def test_portfolio_missing() -> None:
    r = _run(None)
    assert r.overall == "REJECT"
    for name in (
        "CASH",
        "SELLABLE",
        "RESTRICTED",
        "POST_TRADE_WEIGHT",
        "POST_TRADE_HHI",
        "POST_TRADE_TOP3",
        "LIQUIDITY_DAYS",
    ):
        c = next(x for x in r.checks if x.name == name)
        assert c.severity == "REJECT"
        assert c.reason == "PORTFOLIO_MISSING"


def test_overall_worst() -> None:
    port = PortfolioView(
        cash_vnd=Decimal("1"),
        holdings=(),
        restricted=frozenset({"VIC"}),
    )
    r = _run(port)
    assert r.overall == "REJECT"
    assert next(c for c in r.checks if c.name == "RESTRICTED").severity == "REJECT"
