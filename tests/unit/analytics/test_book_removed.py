"""FORMULAS §B6 — removed depth; far-end scroll-out of visible window is NOT removal."""

from __future__ import annotations

from undercurrent.analytics.book import (
    BookLevel,
    BookSide,
    BookSnapshot,
    removed_depth,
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


def test_ask_qty_drop_still_visible() -> None:
    # prev ask 101@15,102@25,103@35; cur 101@10,102@25,103@35
    # Rem_101 = max(0,15-10)=5; others 0 → Removed_ask=5
    prev = _snap([(100.0, 10)], [(101.0, 15), (102.0, 25), (103.0, 35)])
    cur = _snap([(100.0, 10)], [(101.0, 10), (102.0, 25), (103.0, 35)])
    assert removed_depth(prev, cur, side=BookSide.ASK) == 5
    per = removed_depth_per_level(prev, cur, side=BookSide.ASK)
    assert per[101.0] == 5


def test_ask_far_end_scroll_out_not_removed() -> None:
    # Better ask appears → worst level scrolls off the far end.
    # prev asks 101,102,103; cur asks 100,101,102; amax_t=102
    # p=103 > amax → scrolled out → NOT in Removed
    # Rem_101 = max(0,15-10)=5 if qty also drops; here keep 101@15 → Rem_101=0
    # Rem_102 = 0; Rem_103 excluded
    prev = _snap([(99.0, 10)], [(101.0, 15), (102.0, 25), (103.0, 35)])
    cur = _snap([(99.0, 10)], [(100.0, 20), (101.0, 15), (102.0, 25)])
    assert removed_depth(prev, cur, side=BookSide.ASK) == 0
    assert 103.0 not in removed_depth_per_level(prev, cur, side=BookSide.ASK)


def test_bid_far_end_scroll_out_not_removed() -> None:
    # Better bid appears → lowest bid scrolls off far end.
    # prev bids 100,99,98; cur 101,100,99; bmin_t=99
    # p=98 < bmin → scrolled out → not removed
    prev = _snap([(100.0, 10), (99.0, 20), (98.0, 30)], [(102.0, 10)])
    cur = _snap([(101.0, 10), (100.0, 10), (99.0, 20)], [(102.0, 10)])
    assert removed_depth(prev, cur, side=BookSide.BID) == 0
    assert 98.0 not in removed_depth_per_level(prev, cur, side=BookSide.BID)


def test_ask_level_absent_but_inside_window() -> None:
    # prev 101@15,102@25,103@35; cur only 101@15,103@35 (102 gone)
    # amax=103 → 102 ≤ 103 → Rem_102 = 25
    prev = _snap([(100.0, 10)], [(101.0, 15), (102.0, 25), (103.0, 35)])
    cur = _snap([(100.0, 10)], [(101.0, 15), (103.0, 35)])
    assert removed_depth(prev, cur, side=BookSide.ASK) == 25
    assert removed_depth_per_level(prev, cur, side=BookSide.ASK)[102.0] == 25


def test_ask_l1_depleted_counts_as_removed() -> None:
    # L1 gone, L2 becomes new best — still p ≤ amax → Rem_101=15
    prev = _snap([(100.0, 10)], [(101.0, 15), (102.0, 25)])
    cur = _snap([(100.0, 10)], [(102.0, 25)])
    assert removed_depth_per_level(prev, cur, side=BookSide.ASK)[101.0] == 15
