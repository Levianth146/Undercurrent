"""FORMULAS §B8a — STALE_BOOK A→B→A look-ahead filter."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from undercurrent.analytics.book import (
    BookLevel,
    BookSide,
    BookSnapshot,
    books_equal,
    is_stale_book_reversion,
    level_qty_in_window,
    net_cancel,
    pull_confirmed,
)


def _snap(
    asks: list[tuple[float, int]],
    bids: list[tuple[float, int]] | None = None,
) -> BookSnapshot:
    return BookSnapshot(
        bid=[BookLevel(p, q) for p, q in (bids or [(100.0, 10)])],
        ask=[BookLevel(p, q) for p, q in asks],
    )


def test_stale_book_a_b_a_within_one_second() -> None:
    a = _snap([(101.0, 50), (102.0, 60), (103.0, 70)])
    b = _snap([(101.0, 1), (102.0, 60), (103.0, 70)])  # flicker
    a2 = _snap([(101.0, 50), (102.0, 60), (103.0, 70)])
    t0 = datetime(2026, 11, 16, 2, 0, 0, tzinfo=UTC)
    assert books_equal(a, a2)
    assert is_stale_book_reversion(
        a, b, a2, prev_ts=t0, next_ts=t0 + timedelta(milliseconds=300), max_sec=1.0
    )
    assert not is_stale_book_reversion(
        a, b, a2, prev_ts=t0, next_ts=t0 + timedelta(seconds=2), max_sec=1.0
    )


def test_net_cancel_and_confirm() -> None:
    # Hand: q0=1000, q_t1=100, exec=50 → NetCancel=850 ≥ 0.8*1000
    assert net_cancel(qty0=1000, qty_t1=100, exec_sum=50) == 850
    assert pull_confirmed(q_t1=100, q_next=100) is True
    assert pull_confirmed(q_t1=100, q_next=200) is False  # restored


def test_level_qty_in_window_absent_vs_outside() -> None:
    snap = _snap([(21100.0, 50), (21150.0, 40), (21200.0, 30)])
    assert level_qty_in_window(snap, side=BookSide.ASK, price=21150.0) == 40
    assert level_qty_in_window(snap, side=BookSide.ASK, price=21175.0) == 0  # in window
    assert level_qty_in_window(snap, side=BookSide.ASK, price=21300.0) is None  # outside
