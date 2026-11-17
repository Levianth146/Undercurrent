"""FORMULAS §B5 — virtual book: trades before book update (VIC-style)."""

from __future__ import annotations

from undercurrent.analytics.book import (
    BookLevel,
    BookSide,
    BookSnapshot,
    VirtualBookState,
    cancellations_per_level,
    removed_depth_per_level,
)


def _snap(
    bids: list[tuple[float, int]],
    asks: list[tuple[float, int]],
) -> BookSnapshot:
    return BookSnapshot(
        bid=[BookLevel(p, q) for p, q in bids],
        ask=[BookLevel(p, q) for p, q in asks],
    )


def test_virtual_book_credits_exec_before_book_drop() -> None:
    # Hand oracle (VIC-shaped): observed bids 248900@4400, 248800@5800, 248700@7600
    # ΔV +4400, +5800, +7600 on unchanged book (last walks down), then book drops those
    # levels. Exec at each price equals qty → Cancel = 0.
    observed = _snap(
        [(248900.0, 4400), (248800.0, 5800), (248700.0, 7600)],
        [(249100.0, 100), (249200.0, 100), (249300.0, 100)],
    )
    vb = VirtualBookState()
    vb.reset(observed)

    a1 = vb.on_interval(
        cur=observed, delta_vol=4400, last_px=248900.0, prev_last=248900.0
    )
    assert a1.side is BookSide.BID
    assert a1.exec_bid.get(248900.0) == 4400
    assert a1.book_changed is False

    a2 = vb.on_interval(
        cur=observed, delta_vol=5800, last_px=248800.0, prev_last=248900.0
    )
    assert a2.exec_bid.get(248800.0) == 5800

    a3 = vb.on_interval(
        cur=observed, delta_vol=7600, last_px=248700.0, prev_last=248800.0
    )
    assert a3.exec_bid.get(248700.0) == 7600

    dropped = _snap(
        [(248600.0, 3100), (248500.0, 8100), (248300.0, 5000)],
        [(249100.0, 100), (249200.0, 100), (249300.0, 100)],
    )
    a4 = vb.on_interval(
        cur=dropped, delta_vol=2200, last_px=248600.0, prev_last=248700.0
    )
    assert a4.book_changed is True
    since = a4.exec_bid_since_observed
    assert since.get(248900.0) == 4400
    assert since.get(248800.0) == 5800
    assert since.get(248700.0) == 7600

    rem = removed_depth_per_level(observed, dropped, side=BookSide.BID)
    assert rem.get(248900.0) == 4400
    assert rem.get(248800.0) == 5800
    assert rem.get(248700.0) == 7600
    cancel = cancellations_per_level(rem, since, ambiguous=False)
    assert cancel.get(248900.0, 0) == 0
    assert cancel.get(248800.0, 0) == 0
    assert cancel.get(248700.0, 0) == 0
