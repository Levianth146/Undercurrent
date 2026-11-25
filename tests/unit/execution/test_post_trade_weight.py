"""FORMULAS §C6 — POST_TRADE_WEIGHT includes existing qty + working buys + new Q.

Hand arithmetic (VIC second 10bn buy after an earlier fill):
  cash 40e9, VIC 50300 @ 240_000 = 12.072e9, VNM 6000 @ 65_000 = 0.39e9,
  HPG 20000 @ 27_000 = 0.54e9 → NAV ≈ 53.002e9 before new order.
  BUY Q=41400 @ mid 241_500 → post VIC = 91700 · 241_500 = 22.14555e9;
  cash_after ≈ 40e9 − 41400·241_500·1.0015 ≈ 29.988e9;
  NAV ≈ 29.988 + 22.146 + 0.39 + 0.54 = 53.064e9;
  w_VIC ≈ 22.146/53.064 ≈ 0.417 ≈ 41.7% → REJECT (cap 0.30).

Marking every name at VIC mid (bug) inflates VNM/HPG and understates w to ~21%.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from undercurrent.execution.impact import BookLevel, build_ev_profile
from undercurrent.execution.pretrade import (
    BookSnapshot,
    default_paths,
    load_fees,
    load_limits,
    post_trade_weight_inputs,
    pretrade,
)
from undercurrent.risk.portfolio import Holding, PortfolioView

HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def _book(mid: Decimal = Decimal("241500")) -> BookSnapshot:
    ts = datetime(2026, 11, 19, 13, 30, tzinfo=HCM)
    tick = Decimal("100")
    return BookSnapshot(
        exchange_ts=ts,
        recv_ts=ts,
        phase="CONT_PM",
        bids=(BookLevel(mid - tick, 50_000),),
        asks=(BookLevel(mid, 50_000),),
        ceil_px=mid * Decimal("2"),
        floor_px=mid / Decimal("2"),
    )


def _run(
    portfolio: PortfolioView,
    *,
    notional: Decimal = Decimal("10000000000"),
    marks: dict[str, Decimal] | None = None,
    side: str = "BUY",
):
    lp, fp, _ = default_paths()
    return pretrade(
        symbol="VIC",
        side=side,  # type: ignore[arg-type]
        notional_vnd=notional if side == "BUY" else None,
        quantity=10_000 if side == "SELL" else None,
        as_of=datetime(2026, 11, 19, 13, 30, tzinfo=HCM),
        book=_book(),
        adv20_vnd=Decimal("5e11"),
        sigma_d=0.02,
        ev=build_ev_profile(
            prior_session_slot_vols={i: [1e5] for i in range(50)},
            n_prior_sessions=5,
            adv20_shares=1e7,
        ),
        portfolio=portfolio,
        limits=load_limits(lp),
        fees=load_fees(fp),
        universe=["VIC"],
        marks=marks,
    )


def test_weight_with_existing_position_rejects() -> None:
    """Existing VIC MTM + new 10bn → ~42% → REJECT (not ~21% WARN)."""
    port = PortfolioView(
        cash_vnd=Decimal("40000000000"),
        holdings=(
            Holding("VIC", 50_300, 0),
            Holding("VNM", 5_000, 1_000),
            Holding("HPG", 20_000, 0),
        ),
        restricted=frozenset(),
    )
    marks = {
        "VIC": Decimal("240000"),
        "VNM": Decimal("65000"),
        "HPG": Decimal("27000"),
    }
    r = _run(port, marks=marks)
    w = next(c for c in r.checks if c.name == "POST_TRADE_WEIGHT")
    assert w.severity == "REJECT"
    assert float(w.measured) > 0.40
    assert float(w.measured) < 0.45


def test_weight_without_existing_position_pass_near_warn() -> None:
    """Fresh name: ~order/NAV ≈ 19.6% → PASS (warn floor is 20%)."""
    port = PortfolioView(
        cash_vnd=Decimal("50000000000"),
        holdings=(
            Holding("VNM", 5_000, 1_000),
            Holding("HPG", 20_000, 0),
        ),
        restricted=frozenset(),
    )
    marks = {
        "VIC": Decimal("241500"),
        "VNM": Decimal("65000"),
        "HPG": Decimal("27000"),
    }
    r = _run(port, marks=marks)
    w = next(c for c in r.checks if c.name == "POST_TRADE_WEIGHT")
    assert w.severity == "PASS"
    assert 0.18 < float(w.measured) < 0.20


def test_sell_reducing_weight() -> None:
    """SELL shrinks post-trade weight vs holding unchanged."""
    port = PortfolioView(
        cash_vnd=Decimal("40000000000"),
        holdings=(Holding("VIC", 50_300, 0),),
        restricted=frozenset(),
    )
    marks = {"VIC": Decimal("240000")}
    buy_like = _run(port, marks=marks)  # still a BUY to get Q scale baseline
    # Compare post-trade qty helper: sell 10k from 50300
    post_buy = post_trade_weight_inputs(
        portfolio=port,
        symbol="VIC",
        side="BUY",
        Q=41_400,
        mid=Decimal("241500"),
        marks=marks,
        p_hat=Decimal("241500"),
        fee_rate=Decimal("0.0015"),
    )
    post_sell = post_trade_weight_inputs(
        portfolio=port,
        symbol="VIC",
        side="SELL",
        Q=10_000,
        mid=Decimal("241500"),
        marks=marks,
        p_hat=Decimal("241500"),
        fee_rate=Decimal("0.0025"),
    )
    assert post_sell.weight < post_buy.weight
    assert post_sell.post_qty == 40_300
    assert post_buy.post_qty == 91_700
    _ = buy_like


def test_working_buy_reserve_adds_to_weight() -> None:
    """Open WORKING BUY qty on same symbol counts toward post-trade weight."""
    base = PortfolioView(
        cash_vnd=Decimal("40000000000"),
        holdings=(Holding("VIC", 10_000, 0),),
        restricted=frozenset(),
        open_buy_qty={"VIC": 40_300},
        open_buy_reserves_vnd=Decimal("10000000000"),
    )
    marks = {"VIC": Decimal("240000")}
    with_res = post_trade_weight_inputs(
        portfolio=base,
        symbol="VIC",
        side="BUY",
        Q=41_400,
        mid=Decimal("241500"),
        marks=marks,
        p_hat=Decimal("241500"),
        fee_rate=Decimal("0.0015"),
    )
    bare = PortfolioView(
        cash_vnd=Decimal("40000000000"),
        holdings=(Holding("VIC", 10_000, 0),),
        restricted=frozenset(),
    )
    without = post_trade_weight_inputs(
        portfolio=bare,
        symbol="VIC",
        side="BUY",
        Q=41_400,
        mid=Decimal("241500"),
        marks=marks,
        p_hat=Decimal("241500"),
        fee_rate=Decimal("0.0015"),
    )
    assert with_res.post_qty == 10_000 + 40_300 + 41_400
    assert with_res.weight > without.weight


def test_wrong_uniform_mid_mark_understates_weight() -> None:
    """Regression: valuing VNM/HPG at VIC mid understates weight (order-42 bug)."""
    # Seed-like cash 50bn + VIC 10k (first 10bn buy) — buggy mid-for-all → ~21% WARN
    port = PortfolioView(
        cash_vnd=Decimal("50000000000"),
        holdings=(
            Holding("VIC", 10_000, 0),
            Holding("VNM", 5_000, 1_000),
            Holding("HPG", 20_000, 0),
        ),
        restricted=frozenset(),
    )
    correct = post_trade_weight_inputs(
        portfolio=port,
        symbol="VIC",
        side="BUY",
        Q=40_300,
        mid=Decimal("248139"),
        marks={
            "VIC": Decimal("248139"),
            "VNM": Decimal("65000"),
            "HPG": Decimal("27000"),
        },
        p_hat=Decimal("248139"),
        fee_rate=Decimal("0.0015"),
    )
    buggy = post_trade_weight_inputs(
        portfolio=port,
        symbol="VIC",
        side="BUY",
        Q=40_300,
        mid=Decimal("248139"),
        marks={
            "VIC": Decimal("248139"),
            "VNM": Decimal("248139"),
            "HPG": Decimal("248139"),
        },
        p_hat=Decimal("248139"),
        fee_rate=Decimal("0.0015"),
    )
    assert correct.weight > buggy.weight
    assert abs(buggy.weight - 0.2119) < 0.01
    assert correct.weight > 0.22
