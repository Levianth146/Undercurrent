from datetime import datetime, timedelta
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

HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def test_stale_book_asof() -> None:
    lp, fp, _ = default_paths()
    limits, fees = load_limits(lp), load_fees(fp)
    recv = datetime(2026, 11, 16, 10, 0, 0, tzinfo=HCM)
    as_of = recv + timedelta(seconds=15)
    book = BookSnapshot(
        exchange_ts=recv,
        recv_ts=recv,
        phase="CONT_AM",
        bids=(BookLevel(Decimal("100"), 100),),
        asks=(BookLevel(Decimal("101"), 100),),
        ceil_px=Decimal("110"),
        floor_px=Decimal("90"),
    )
    r = pretrade(
        symbol="VIC",
        side="BUY",
        quantity=100,
        as_of=as_of,
        book=book,
        adv20_vnd=Decimal("1e12"),
        sigma_d=0.02,
        ev=build_ev_profile(
            prior_session_slot_vols={}, n_prior_sessions=0, adv20_shares=1e6
        ),
        portfolio=None,
        limits=limits,
        fees=fees,
        universe=["VIC"],
    )
    assert "STALE_BOOK_ASOF" in r.flags
    assert next(c for c in r.checks if c.name == "DATA_QUALITY").severity == "WARN"


def test_indicative_ato() -> None:
    lp, fp, _ = default_paths()
    limits, fees = load_limits(lp), load_fees(fp)
    ts = datetime(2026, 11, 16, 9, 0, tzinfo=HCM)
    book = BookSnapshot(
        exchange_ts=ts,
        recv_ts=ts,
        phase="ATO",
        bids=(BookLevel(Decimal("100"), 100),),
        asks=(BookLevel(Decimal("101"), 100),),
        ceil_px=Decimal("110"),
        floor_px=Decimal("90"),
    )
    r = pretrade(
        symbol="VIC",
        side="BUY",
        quantity=100,
        as_of=ts,
        book=book,
        adv20_vnd=Decimal("1e12"),
        sigma_d=0.02,
        portfolio=None,
        limits=limits,
        fees=fees,
        universe=["VIC"],
    )
    assert "INDICATIVE_ONLY" in r.flags
    assert r.overall != "PASS"


def test_no_book_data_missing() -> None:
    lp, fp, _ = default_paths()
    limits, fees = load_limits(lp), load_fees(fp)
    r = pretrade(
        symbol="VIC",
        side="BUY",
        quantity=100,
        book=None,
        adv20_vnd=None,
        sigma_d=None,
        portfolio=None,
        limits=limits,
        fees=fees,
        universe=["VIC"],
    )
    assert "DATA_MISSING" in r.flags
    assert next(c for c in r.checks if c.name == "DATA_QUALITY").severity == "REJECT"
