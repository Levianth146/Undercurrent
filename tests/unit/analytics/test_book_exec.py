"""FORMULAS §B5 — multi-level exec attribution + AMBIGUOUS_EXEC."""

from __future__ import annotations

from undercurrent.analytics.book import (
    BookLevel,
    BookSide,
    BookSnapshot,
    attribute_exec,
    trade_side_exec,
)


def _snap(
    bids: list[tuple[float, int]],
    asks: list[tuple[float, int]],
) -> BookSnapshot:
    return BookSnapshot(
        bid=[BookLevel(price=p, qty=q) for p, q in bids],
        ask=[BookLevel(price=p, qty=q) for p, q in asks],
    )


PREV = _snap(
    [(100.0, 10), (99.0, 20), (98.0, 30)],
    [(101.0, 15), (102.0, 25), (103.0, 35)],
)


def test_ask_side_walk_multi_level() -> None:
    # ΔV=30, last=102, VWAP at/above a1 → ask-side walk
    # L1 101@15 → Exec(101)=15; rem=15
    # L2 102@25, 102 ≤ last=102 → Exec(102)=15; rem=0
    # Exec_ask total=30
    # Implied VWAP = (101*15 + 102*15)/30 = (1515+1530)/30 = 101.5
    # ΔVal = 101.5*30 = 3045 matches → not ambiguous
    r = attribute_exec(
        prev=PREV,
        delta_vol=30,
        delta_val=3045.0,
        last_px=102.0,
        prev_last=100.0,
        exchange="HOSE",
    )
    assert r.ambiguous is False
    assert "AMBIGUOUS_EXEC" not in r.flags
    assert r.exec_ask[101.0] == 15
    assert r.exec_ask[102.0] == 15
    assert sum(r.exec_bid.values()) == 0
    assert r.side is BookSide.ASK


def test_ask_walk_stops_beyond_last() -> None:
    # ΔV=40, last=101 → only L1 (101) can be walked; Exec(101)=15, remainder
    # not allocated past last (Lee–Ready remainder still on ask side totals
    # via wrapper; per-level map only levels ≤ last_t)
    r = attribute_exec(
        prev=PREV,
        delta_vol=40,
        delta_val=101.0 * 40,
        last_px=101.0,
        prev_last=100.0,
        exchange="HOSE",
    )
    assert r.exec_ask.get(101.0, 0) == 15
    assert r.exec_ask.get(102.0, 0) == 0
    # unallocated remainder beyond visible ≤ last stays off per-level map
    assert sum(r.exec_ask.values()) == 15


def test_ambiguous_vwap_outside_book() -> None:
    # VWAP far above ask book (105) while ΔV>0 → AMBIGUOUS_EXEC
    r = attribute_exec(
        prev=PREV,
        delta_vol=10,
        delta_val=1050.0,  # VWAP=105 outside [98,103]
        last_px=105.0,
        prev_last=100.0,
        exchange="HOSE",
    )
    assert r.ambiguous is True
    assert "AMBIGUOUS_EXEC" in r.flags


def test_ambiguous_implied_vwap_mismatch() -> None:
    # Allocate ask walk ΔV=15 at L1 only → implied VWAP=101
    # but given VWAP=102 (ΔVal=1530) differs by > 1 tick (HOSE tick at ~101 is 50?
    # prices here are toy units with tick=1 via exchange stub — use HNX tick 100
    # for large prices). Use HOSE prices in mid band with tick 50:
    prev = _snap([(21100.0, 100)], [(21150.0, 100), (21200.0, 100)])
    # Walk L1 only ΔV=100 → implied=21150; given VWAP=21250 (diff=100 > 1 tick=50)
    r = attribute_exec(
        prev=prev,
        delta_vol=100,
        delta_val=21250.0 * 100,
        last_px=21150.0,
        prev_last=21100.0,
        exchange="HOSE",
    )
    assert r.ambiguous is True
    assert "AMBIGUOUS_EXEC" in r.flags


def test_trade_side_exec_wrapper_totals() -> None:
    # Thin wrapper keeps F003 call site: (exec_bid, exec_ask) totals
    eb, ea = trade_side_exec(
        prev=PREV,
        last_px=101.0,
        prev_last=100.0,
        delta_vol=100,
        delta_val=101.0 * 100,
    )
    assert ea == 15  # only L1 ≤ last; multi-level attributed
    assert eb == 0


def test_zero_delta_empty() -> None:
    r = attribute_exec(
        prev=PREV,
        delta_vol=0,
        delta_val=0.0,
        last_px=101.0,
        prev_last=100.0,
        exchange="HOSE",
    )
    assert r.exec_ask == {}
    assert r.exec_bid == {}
    assert r.ambiguous is False
