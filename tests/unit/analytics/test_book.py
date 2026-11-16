"""FORMULAS §B1–B7 — hand-computed book primitives (L1–L3)."""

from __future__ import annotations

import pytest

from undercurrent.analytics.book import (
    BookLevel,
    BookSide,
    BookSnapshot,
    cancellations,
    depth_vnd,
    obi,
    ofi_l1_l3,
    removed_depth,
    spread_ticks,
    trade_side_exec,
    wobi,
)

# Hand fixture L1–L3:
# bid: 100@10, 99@20, 98@30
# ask: 101@15, 102@25, 103@35
# mid = 100.5; tick=100 (HOSE band assume tick=100 for prices in VND hundreds?
# For spread_ticks we pass tick_size explicitly.
# spread = 101-100 = 1 VND → if tick=1, spread_ticks=1


def _snap(
    bids: list[tuple[float, int]],
    asks: list[tuple[float, int]],
) -> BookSnapshot:
    return BookSnapshot(
        bid=[BookLevel(price=p, qty=q) for p, q in bids],
        ask=[BookLevel(price=p, qty=q) for p, q in asks],
    )


PREV = _snap([(100.0, 10), (99.0, 20), (98.0, 30)], [(101.0, 15), (102.0, 25), (103.0, 35)])
CUR = _snap([(100.0, 8), (99.0, 20), (98.0, 30)], [(101.0, 20), (102.0, 25), (103.0, 35)])


def test_spread_ticks_hand() -> None:
    # (101-100)/1 = 1
    assert spread_ticks(PREV, tick_size=1.0) == pytest.approx(1.0)


def test_depth_vnd_hand() -> None:
    # Dbid_vnd = 100*10+99*20+98*30 = 1000+1980+2940 = 5920
    # Dask_vnd = 101*15+102*25+103*35 = 1515+2550+3605 = 7670
    db, da = depth_vnd(PREV)
    assert db == pytest.approx(5920.0)
    assert da == pytest.approx(7670.0)


def test_obi_wobi_bounds() -> None:
    # Dbid shares = 60, Dask = 75; OBI = (60-75)/(60+75) = -15/135 = -1/9
    o = obi(PREV)
    assert o is not None
    assert -1.0 <= o <= 1.0
    assert o == pytest.approx(-15.0 / 135.0)
    w = wobi(PREV)
    assert w is not None
    assert -1.0 <= w <= 1.0


def test_ofi_l1_only_change_hand() -> None:
    # L1 bid: price same 100, qty 10→8: e_b = 1*8 - 1*10 = -2 (b_t <= b_{t-1} and >= so both)
    # Cont formula: e_b = 1[b_t >= b_{t-1}]·qb_t − 1[b_t <= b_{t-1}]·qb_{t-1}
    # same price: both indicators 1 → e_b = 8 - 10 = -2
    # L1 ask: 101→101, qty 15→20: e_a = 20 - 15 = 5
    # L2/L3 unchanged → 0
    # OFI = (-2 - 5) + 0 + 0 = -7
    assert ofi_l1_l3(PREV, CUR) == -7


def test_missing_side_none() -> None:
    empty_ask = BookSnapshot(
        bid=[BookLevel(100.0, 10)],
        ask=[],
    )
    assert spread_ticks(empty_ask, tick_size=1.0) is None
    assert obi(empty_ask) is None


def test_trade_side_exec_ask() -> None:
    # FORMULAS §B5 multi-level: last=101 bounds walk to L1 only → Exec_ask=15
    # (ΔV=100 but only 15 visible ≤ last_t)
    eb, ea = trade_side_exec(
        prev=PREV,
        last_px=101.0,
        prev_last=100.0,
        delta_vol=100,
        delta_val=101.0 * 100,
    )
    assert ea == 15
    assert eb == 0


def test_removed_and_cancel() -> None:
    # Ask L1 qty 15→20: removed at 101 = max(0, 15-20)=0
    rem_ask = removed_depth(PREV, CUR, side=BookSide.ASK)
    assert rem_ask == 0
    # Bid L1 10→8: rem = 2
    rem_bid = removed_depth(PREV, CUR, side=BookSide.BID)
    assert rem_bid == 2
    # cancel = rem - exec; exec_bid=0 → cancel_bid=2
    cb, ca = cancellations(removed_bid=rem_bid, removed_ask=rem_ask, exec_bid=0, exec_ask=0)
    assert cb == 2
    assert ca == 0
