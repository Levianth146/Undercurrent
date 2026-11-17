"""STALE_BOOK_ASOF — feed-wide failure / disconnect / pathological (FORMULAS §C)."""

from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from undercurrent.execution.book_freshness import (
    FeedHealth,
    as_of_in_disconnect,
    is_stale_book_asof,
)
from undercurrent.execution.impact import BookLevel, build_ev_profile
from undercurrent.execution.pretrade import (
    BookSnapshot,
    default_paths,
    load_fees,
    load_limits,
    pretrade,
)

HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def _book(ts: datetime, *, phase: str = "CONT_AM") -> BookSnapshot:
    return BookSnapshot(
        exchange_ts=ts,
        recv_ts=ts,
        phase=phase,
        bids=(BookLevel(Decimal("100"), 100),),
        asks=(BookLevel(Decimal("101"), 100),),
        ceil_px=Decimal("110"),
        floor_px=Decimal("90"),
        last_recv_ts=ts,
    )


def _run(*, as_of: datetime, book: BookSnapshot, health: FeedHealth):
    lp, fp, _ = default_paths()
    return pretrade(
        symbol="GVR",
        side="BUY",
        quantity=100,
        as_of=as_of,
        book=book,
        adv20_vnd=Decimal("1e12"),
        sigma_d=0.02,
        ev=build_ev_profile(
            prior_session_slot_vols={}, n_prior_sessions=0, adv20_shares=1e6
        ),
        feed_health=health,
        portfolio=None,
        limits=load_limits(lp),
        fees=load_fees(fp),
        universe=["GVR"],
    )


def test_quiet_symbol_other_symbols_active_not_stale() -> None:
    """GVR-like silence 40 s with other symbols active → no STALE_BOOK_ASOF."""
    t0 = datetime(2026, 11, 16, 10, 0, 0, tzinfo=HCM)
    as_of = t0 + timedelta(seconds=40)
    health = FeedHealth(
        in_disconnect=False,
        feed_silent=False,  # other names still tick
        book_age_s=40.0,
        p99_gap_s=27.9,
    )
    assert is_stale_book_asof(phase="CONT_AM", health=health) is False
    r = _run(as_of=as_of, book=_book(t0), health=health)
    assert "STALE_BOOK_ASOF" not in r.flags
    assert r.integrity["book_age_s"] == 40.0
    assert r.integrity["p99_gap_s"] == 27.9


def test_global_feed_silent_15s_flags() -> None:
    """No stockInfo from any symbol for 15 s → STALE_BOOK_ASOF."""
    t0 = datetime(2026, 11, 16, 10, 0, 0, tzinfo=HCM)
    as_of = t0 + timedelta(seconds=15)
    health = FeedHealth(
        in_disconnect=False,
        feed_silent=True,
        book_age_s=15.0,
        p99_gap_s=3.2,
    )
    assert is_stale_book_asof(phase="CONT_AM", health=health) is True
    r = _run(as_of=as_of, book=_book(t0), health=health)
    assert "STALE_BOOK_ASOF" in r.flags
    assert next(c for c in r.checks if c.name == "DATA_QUALITY").severity == "WARN"


def test_as_of_inside_conn_disconnect_flags() -> None:
    """as_of inside a _conn disconnect→connected window → STALE_BOOK_ASOF."""
    t0 = datetime(2026, 11, 16, 10, 0, 0, tzinfo=HCM)
    disc = t0 + timedelta(seconds=5)
    recon = t0 + timedelta(seconds=25)
    as_of = t0 + timedelta(seconds=15)
    assert as_of_in_disconnect(as_of, [(disc, recon)]) is True
    health = FeedHealth(
        in_disconnect=True,
        feed_silent=False,
        book_age_s=5.0,
        p99_gap_s=3.0,
    )
    r = _run(as_of=as_of, book=_book(t0 + timedelta(seconds=5)), health=health)
    assert "STALE_BOOK_ASOF" in r.flags


def test_pathological_30min_silence_flags() -> None:
    health = FeedHealth(
        in_disconnect=False,
        feed_silent=False,
        book_age_s=31 * 60,
        p99_gap_s=30.0,
    )
    assert is_stale_book_asof(phase="CONT_AM", health=health) is True
    assert is_stale_book_asof(phase="ATO", health=health) is False


def test_indicative_ato() -> None:
    lp, fp, _ = default_paths()
    ts = datetime(2026, 11, 16, 9, 0, tzinfo=HCM)
    r = pretrade(
        symbol="VIC",
        side="BUY",
        quantity=100,
        as_of=ts,
        book=_book(ts, phase="ATO"),
        adv20_vnd=Decimal("1e12"),
        sigma_d=0.02,
        portfolio=None,
        limits=load_limits(lp),
        fees=load_fees(fp),
        universe=["VIC"],
    )
    assert "INDICATIVE_ONLY" in r.flags
    assert r.overall != "PASS"


def test_no_book_data_missing() -> None:
    lp, fp, _ = default_paths()
    r = pretrade(
        symbol="VIC",
        side="BUY",
        quantity=100,
        book=None,
        adv20_vnd=None,
        sigma_d=None,
        portfolio=None,
        limits=load_limits(lp),
        fees=load_fees(fp),
        universe=["VIC"],
    )
    assert "DATA_MISSING" in r.flags
    assert next(c for c in r.checks if c.name == "DATA_QUALITY").severity == "REJECT"
