"""Property invariants for FORMULAS §B book primitives."""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from undercurrent.analytics.book import BookLevel, BookSnapshot, obi, ofi_l1_l3, wobi


def _level(price: float, qty: int) -> BookLevel:
    return BookLevel(price=price, qty=qty)


@st.composite
def book_snap(draw: st.DrawFn) -> BookSnapshot:
    b1 = draw(st.floats(min_value=10.0, max_value=1000.0, allow_nan=False, allow_infinity=False))
    tick = 1.0
    bids = [
        _level(b1, draw(st.integers(1, 500))),
        _level(b1 - tick, draw(st.integers(1, 500))),
        _level(b1 - 2 * tick, draw(st.integers(1, 500))),
    ]
    asks = [
        _level(b1 + tick, draw(st.integers(1, 500))),
        _level(b1 + 2 * tick, draw(st.integers(1, 500))),
        _level(b1 + 3 * tick, draw(st.integers(1, 500))),
    ]
    return BookSnapshot(bid=bids, ask=asks)


@given(book_snap())
@settings(max_examples=40)
def test_obi_wobi_in_unit_interval(snap: BookSnapshot) -> None:
    o = obi(snap)
    w = wobi(snap)
    assert o is not None and -1.0 <= o <= 1.0
    assert w is not None and -1.0 <= w <= 1.0


@given(book_snap(), book_snap())
@settings(max_examples=30)
def test_ofi_finite(prev: BookSnapshot, cur: BookSnapshot) -> None:
    v = ofi_l1_l3(prev, cur)
    assert isinstance(v, int)
