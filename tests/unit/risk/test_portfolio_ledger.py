"""F007 portfolio ledger — YAML + prior fills, T+2, continuity across days."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from undercurrent.market_rules import settle_date
from undercurrent.risk.portfolio import SimPortfolioProvider
from undercurrent.risk.portfolio_ledger import (
    FillEvent,
    WorkingReserve,
    open_portfolio_as_of,
    rebuild_opening,
    session_start,
)

HCM = ZoneInfo("Asia/Ho_Chi_Minh")
INIT = "configs/portfolio_init.yaml"


def _buy_fill(
    *,
    fill_id: int,
    ts: datetime,
    qty: int = 1000,
    px: Decimal = Decimal("100000"),
    fee: Decimal = Decimal("150"),
) -> FillEvent:
    return FillEvent(
        fill_id=fill_id,
        order_id=1,
        side="BUY",
        symbol="VIC",
        ts=ts,
        px=px,
        qty=qty,
        fee_vnd=fee,
        config_hash="cfg",
    )


def test_session_start_is_midnight_hcm() -> None:
    d = date(2026, 11, 16)
    assert session_start(d) == datetime(2026, 11, 16, 0, 0, tzinfo=HCM)


def test_buy_d1_unsettled_d2_settled_d3() -> None:
    """Trade Wed 2026-04-29 → unsettled Fri open path via holiday T+2 → settled Tue 5/5."""
    # Use Nov week for clearer D1/D2/D3 without holidays:
    # Mon 16 buy → unsettled Tue 17 → settled Wed 18 (T+2)
    d1, d2, d3 = date(2026, 11, 16), date(2026, 11, 17), date(2026, 11, 18)
    assert settle_date(d1) == d3
    fills = [
        _buy_fill(
            fill_id=1,
            ts=datetime(2026, 11, 16, 13, 5, tzinfo=HCM),
            qty=1000,
            px=Decimal("248000"),
            fee=Decimal("372"),
        )
    ]
    seed = SimPortfolioProvider(INIT)
    seed.load()
    base_vic = seed.get().qty("VIC")  # type: ignore[union-attr]
    base_cash = seed.cash_vnd

    open_d2 = rebuild_opening(
        init_path=INIT,
        fills=fills,
        working_reserves=[],
        session_date=d2,
        config_hash="cfg",
    )
    assert open_d2.qty("VIC") == base_vic + 1000
    # still unsettled on D2
    h2 = next(h for h in open_d2.holdings if h.symbol == "VIC")
    assert h2.unsettled_qty == 1000
    assert h2.settled_qty == base_vic
    assert open_d2.cash_vnd == base_cash - (Decimal("248000") * 1000 + Decimal("372"))

    open_d3 = rebuild_opening(
        init_path=INIT,
        fills=fills,
        working_reserves=[],
        session_date=d3,
        config_hash="cfg",
    )
    h3 = next(h for h in open_d3.holdings if h.symbol == "VIC")
    assert h3.unsettled_qty == 0
    assert h3.settled_qty == base_vic + 1000


def test_buy_across_holiday_t2() -> None:
    # Wed 2026-04-29 → settle Tue 2026-05-05
    trade = date(2026, 4, 29)
    settle = settle_date(trade)
    assert settle == date(2026, 5, 5)
    fills = [
        _buy_fill(
            fill_id=7,
            ts=datetime(2026, 4, 29, 10, 0, tzinfo=HCM),
            qty=500,
            px=Decimal("100000"),
            fee=Decimal("75"),
        )
    ]
    # day after trade (Thu 30 is holiday) — use Fri May 1 holiday skip → Mon May 4 still unsettled
    open_before = rebuild_opening(
        init_path=INIT,
        fills=fills,
        working_reserves=[],
        session_date=date(2026, 5, 4),
        config_hash="cfg",
    )
    h = next(x for x in open_before.holdings if x.symbol == "VIC")
    assert h.unsettled_qty == 500

    open_settle = rebuild_opening(
        init_path=INIT,
        fills=fills,
        working_reserves=[],
        session_date=settle,
        config_hash="cfg",
    )
    hs = next(x for x in open_settle.holdings if x.symbol == "VIC")
    assert hs.unsettled_qty == 0
    assert hs.settled_qty >= 500


def test_sell_proceeds_settle_t2() -> None:
    d2, d3 = date(2026, 11, 17), date(2026, 11, 18)
    fills = [
        FillEvent(
            fill_id=2,
            order_id=9,
            side="SELL",
            symbol="VIC",
            ts=datetime(2026, 11, 16, 10, 0, tzinfo=HCM),
            px=Decimal("250000"),
            qty=100,
            fee_vnd=Decimal("625"),  # fee+tax
            config_hash="cfg",
        )
    ]
    seed = SimPortfolioProvider(INIT)
    seed.load()
    base_cash = seed.cash_vnd
    base_settled = seed.get().settled("VIC")  # type: ignore[union-attr]
    proceeds = Decimal("250000") * 100 - Decimal("625")

    open_d2 = rebuild_opening(
        init_path=INIT,
        fills=fills,
        working_reserves=[],
        session_date=d2,
        config_hash="cfg",
    )
    assert open_d2.settled("VIC") == base_settled - 100
    # proceeds not yet in settled cash
    assert open_d2.cash_vnd == base_cash
    assert open_d2.unsettled_cash_vnd == proceeds

    open_d3 = rebuild_opening(
        init_path=INIT,
        fills=fills,
        working_reserves=[],
        session_date=d3,
        config_hash="cfg",
    )
    assert open_d3.cash_vnd == base_cash + proceeds
    assert open_d3.unsettled_cash_vnd == Decimal(0)


def test_working_reserves_carry_overnight() -> None:
    d2 = date(2026, 11, 17)
    view = rebuild_opening(
        init_path=INIT,
        fills=[],
        working_reserves=[
            WorkingReserve(order_id=22, side="BUY", symbol="VIC", cash_vnd=Decimal("1e9"), qty=0)
        ],
        session_date=d2,
        config_hash="cfg",
    )
    assert view.open_buy_reserves_vnd == Decimal("1000000000")
    assert view.available_cash == view.cash_vnd - Decimal("1000000000")


def test_open_as_of_uses_fills_up_to_ts_not_yaml_alone() -> None:
    as_of = datetime(2026, 11, 16, 14, 0, tzinfo=HCM)
    fills = [
        _buy_fill(
            fill_id=1,
            ts=datetime(2026, 11, 16, 13, 0, tzinfo=HCM),
            qty=2000,
            px=Decimal("248000"),
            fee=Decimal("744"),
        ),
        _buy_fill(
            fill_id=2,
            ts=datetime(2026, 11, 16, 15, 0, tzinfo=HCM),  # after as_of — ignored
            qty=5000,
            px=Decimal("248000"),
            fee=Decimal("1860"),
        ),
    ]
    seed = SimPortfolioProvider(INIT)
    seed.load()
    base = seed.get().qty("VIC")  # type: ignore[union-attr]
    view = open_portfolio_as_of(
        init_path=INIT,
        fills=fills,
        working_reserves=[],
        as_of=as_of,
        config_hash="cfg",
    )
    assert view.qty("VIC") == base + 2000


def test_d2_cash_and_hhi_reflect_d1_buy() -> None:
    d1_fill = _buy_fill(
        fill_id=1,
        ts=datetime(2026, 11, 16, 13, 5, tzinfo=HCM),
        qty=10000,
        px=Decimal("248000"),
        fee=Decimal("3720"),
    )
    seed = SimPortfolioProvider(INIT)
    seed.load()
    open_d2 = rebuild_opening(
        init_path=INIT,
        fills=[d1_fill],
        working_reserves=[],
        session_date=date(2026, 11, 17),
        config_hash="cfg",
    )
    # more VIC weight → HHI vs seed-only
    prices = {"VIC": Decimal("248000"), "VNM": Decimal("80000"), "HPG": Decimal("30000")}
    p = SimPortfolioProvider(INIT)
    p.load()
    seed_mark = p.mark(datetime(2026, 11, 17, 9, 0, tzinfo=HCM), prices)
    # apply ledger state into a provider for mark
    p2 = SimPortfolioProvider(INIT)
    p2.load_from_view(open_d2)
    mark2 = p2.mark(datetime(2026, 11, 17, 9, 0, tzinfo=HCM), prices)
    assert mark2["nav"] != seed_mark["nav"]
    assert open_d2.cash_vnd < seed.cash_vnd
    assert mark2["hhi"] != seed_mark["hhi"] or mark2["top1"] != seed_mark["top1"]


def test_replay_d1_twice_same_d2_opening() -> None:
    fills_a = [_buy_fill(fill_id=1, ts=datetime(2026, 11, 16, 13, 5, tzinfo=HCM), qty=1000)]
    # second "replay" same economic fills (new fill_ids ok — order by ts, fill_id)
    fills_b = [_buy_fill(fill_id=99, ts=datetime(2026, 11, 16, 13, 5, tzinfo=HCM), qty=1000)]
    a = rebuild_opening(
        init_path=INIT,
        fills=fills_a,
        working_reserves=[],
        session_date=date(2026, 11, 17),
        config_hash="cfg",
    )
    b = rebuild_opening(
        init_path=INIT,
        fills=fills_b,
        working_reserves=[],
        session_date=date(2026, 11, 17),
        config_hash="cfg",
    )
    assert a.cash_vnd == b.cash_vnd
    assert a.qty("VIC") == b.qty("VIC")
    ha = next(h for h in a.holdings if h.symbol == "VIC")
    hb = next(h for h in b.holdings if h.symbol == "VIC")
    assert (ha.settled_qty, ha.unsettled_qty) == (hb.settled_qty, hb.unsettled_qty)
