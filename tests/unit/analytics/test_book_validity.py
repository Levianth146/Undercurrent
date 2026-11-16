"""FORMULAS §B5a — book validity gates (hand oracles)."""

from __future__ import annotations

import math

from undercurrent.analytics.book import (
    BookLevel,
    BookSnapshot,
    book_interval_valid,
    price_limit_level,
)


def _snap(
    bids: list[tuple[float, int]],
    asks: list[tuple[float, int]],
) -> BookSnapshot:
    return BookSnapshot(
        bid=[BookLevel(price=p, qty=q) for p, q in bids],
        ask=[BookLevel(price=p, qty=q) for p, q in asks],
    )


def test_valid_cont_book() -> None:
    snap = _snap([(100.0, 10)], [(101.0, 10)])
    ok, flags = book_interval_valid(snap, phase="CONT_AM")
    assert ok is True
    assert flags == []


def test_empty_l1_invalid() -> None:
    # empty ask → EMPTY_L1
    snap = BookSnapshot(bid=[BookLevel(100.0, 10)], ask=[])
    ok, flags = book_interval_valid(snap, phase="CONT_AM")
    assert ok is False
    assert "EMPTY_L1" in flags


def test_crossed_locked_invalid() -> None:
    # locked: b1 == a1
    locked = _snap([(100.0, 10)], [(100.0, 10)])
    ok, flags = book_interval_valid(locked, phase="CONT_PM")
    assert ok is False
    assert "CROSSED_OR_LOCKED_BOOK" in flags
    # crossed: b1 > a1
    crossed = _snap([(102.0, 10)], [(101.0, 10)])
    ok2, flags2 = book_interval_valid(crossed, phase="CONT_AM")
    assert ok2 is False
    assert "CROSSED_OR_LOCKED_BOOK" in flags2


def test_non_cont_phase_invalid() -> None:
    snap = _snap([(100.0, 10)], [(101.0, 10)])
    for phase in ("ATO", "ATC", "BREAK", "PT"):
        ok, flags = book_interval_valid(snap, phase=phase)
        assert ok is False
        assert "NON_CONT_PHASE" in flags


def test_nan_l1_invalid() -> None:
    snap = BookSnapshot(
        bid=[BookLevel(float("nan"), 10)],
        ask=[BookLevel(101.0, 10)],
    )
    ok, flags = book_interval_valid(snap, phase="CONT_AM")
    assert ok is False
    assert "NON_NUMERIC_L1" in flags
    assert math.isnan(snap.bid[0].price)


def test_price_limit_level_flag() -> None:
    # FORMULAS §B5a: level at ceiling/floor → PRICE_LIMIT_LEVEL
    assert price_limit_level(105.0, floor=95.0, ceiling=105.0) is True
    assert price_limit_level(95.0, floor=95.0, ceiling=105.0) is True
    assert price_limit_level(100.0, floor=95.0, ceiling=105.0) is False
