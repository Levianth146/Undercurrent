"""FORMULAS §B7 — Cancel = max(0, Rem − Exec); zero on AMBIGUOUS_EXEC."""

from __future__ import annotations

from undercurrent.analytics.book import (
    BookLevel,
    BookSide,
    BookSnapshot,
    cancellations,
    cancellations_per_level,
    removed_depth_per_level,
)


def _snap(
    bids: list[tuple[float, int]],
    asks: list[tuple[float, int]],
) -> BookSnapshot:
    return BookSnapshot(
        bid=[BookLevel(price=p, qty=q) for p, q in bids],
        ask=[BookLevel(price=p, qty=q) for p, q in asks],
    )


def test_cancel_per_level_hand() -> None:
    # prev ask 101@15,102@25; cur 101@0 (absent),102@25 → Rem_101=15
    # Exec_101=10 → Cancel_101 = max(0,15-10)=5
    prev = _snap([(100.0, 10)], [(101.0, 15), (102.0, 25)])
    cur = _snap([(100.0, 10)], [(102.0, 25)])
    rem = removed_depth_per_level(prev, cur, side=BookSide.ASK)
    assert rem[101.0] == 15
    canc = cancellations_per_level(rem, {101.0: 10}, ambiguous=False)
    assert canc[101.0] == 5
    assert sum(canc.values()) == 5


def test_ambiguous_zeros_cancels() -> None:
    rem = {101.0: 15, 102.0: 5}
    canc = cancellations_per_level(rem, {101.0: 10}, ambiguous=True)
    assert canc == {101.0: 0, 102.0: 0}
    # side totals helper also zeros
    cb, ca = cancellations(
        removed_bid=0,
        removed_ask=20,
        exec_bid=0,
        exec_ask=10,
        ambiguous=True,
    )
    assert cb == 0 and ca == 0


def test_cancel_not_negative() -> None:
    # Exec > Rem → Cancel=0
    canc = cancellations_per_level({101.0: 5}, {101.0: 10}, ambiguous=False)
    assert canc[101.0] == 0
