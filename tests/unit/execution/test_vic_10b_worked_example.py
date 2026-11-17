"""VIC 10-tỷ hand oracle — see tests/fixtures/pretrade/vic_10b_2026-11-16.md.

Latest snapshot ≤ as_of: the CONT ask wall book is at exchange_ts
2026-11-16 13:04:03.385507. Use as_of=13:04:03.386 so that snapshot is
selected; as_of=.385000 correctly resolves to the *previous* snapshot.
"""

from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from undercurrent.execution.impact import BookLevel, build_ev_profile
from undercurrent.execution.pretrade import (
    BookSnapshot,
    IntegrityContext,
    default_paths,
    load_fees,
    load_limits,
    pretrade,
)

HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def _limits_fees():
    lp, fp, _ = default_paths()
    return load_limits(lp), load_fees(fp)


def _book(asks: list[BookLevel], ts: datetime) -> BookSnapshot:
    return BookSnapshot(
        exchange_ts=ts,
        recv_ts=ts,
        phase="CONT_PM",
        bids=(BookLevel(Decimal("248000"), 1000),),
        asks=tuple(asks),
        ceil_px=Decimal("272900"),
        floor_px=Decimal("223300"),
    )


def test_vic_visible_fill_at_130403_386() -> None:
    """as_of 13:04:03.386 → includes the 13:04:03.385507 book (hand Q/Q_vis)."""
    limits, fees = _limits_fees()
    snap_ts = datetime(2026, 11, 16, 13, 4, 3, 385507, tzinfo=HCM)
    as_of = datetime(2026, 11, 16, 13, 4, 3, 386000, tzinfo=HCM)
    asks = [
        BookLevel(Decimal("248100"), 200),
        BookLevel(Decimal("248200"), 400),
        BookLevel(Decimal("248300"), 6900),
    ]
    book = _book(asks, snap_ts)
    r = pretrade(
        symbol="VIC",
        side="BUY",
        notional_vnd=Decimal("10000000000"),
        as_of=as_of,
        book=book,
        adv20_vnd=Decimal("500000000000"),
        sigma_d=0.02,
        ev=build_ev_profile(
            prior_session_slot_vols={i: [1e6] for i in range(225)},
            n_prior_sessions=5,
            adv20_shares=2e6,
        ),
        portfolio=None,
        limits=limits,
        fees=fees,
        universe=["VIC"],
    )
    assert r.Q == 40300
    assert r.Q_vis == 7500
    assert abs(r.pct_vis - 7500 / 40300) < 1e-12
    assert r.VWAP_vis == Decimal("1862170000") / Decimal(7500)


def test_vic_after_pull_unreliable() -> None:
    limits, fees = _limits_fees()
    ts = datetime(2026, 11, 16, 13, 4, 38, tzinfo=HCM)
    asks = [
        BookLevel(Decimal("248100"), 200),
        BookLevel(Decimal("248200"), 400),
        BookLevel(Decimal("248400"), 100),
    ]
    book = _book(asks, ts)
    r = pretrade(
        symbol="VIC",
        side="BUY",
        notional_vnd=Decimal("10000000000"),
        as_of=ts,
        book=book,
        adv20_vnd=Decimal("500000000000"),
        sigma_d=0.02,
        integrity=IntegrityContext(
            available=True,
            visible_depth_unreliable=True,
            wall_qty_t0=6900,
            wall_vnd_t0=Decimal("6900") * Decimal("248300"),
            net_cancelled_qty=6700,
            net_cancelled_vnd=Decimal("6700") * Decimal("248300"),
            pulled_qty=6700,
            pulled_vnd=Decimal("6700") * Decimal("248300"),
        ),
        portfolio=None,
        limits=limits,
        fees=fees,
        universe=["VIC"],
    )
    assert "VISIBLE_DEPTH_UNRELIABLE" in r.flags
    assert r.integrity["wall_qty_t0"] == 6900
    assert r.integrity["wall_vnd_t0"] == "1713270000"
    assert r.integrity["net_cancelled_qty"] == 6700
    assert r.integrity["net_cancelled_vnd"] == "1663610000"
    assert r.integrity["pulled_qty"] == 6700
    dq = next(c for c in r.checks if c.name == "DATA_QUALITY")
    assert dq.severity == "WARN"
