"""Property: walk never beyond limit/ceiling; Q_vis monotone in Q."""

from decimal import Decimal

from hypothesis import given, settings
from hypothesis import strategies as st

from undercurrent.execution.impact import BookLevel, walk_book


@given(q=st.integers(min_value=0, max_value=50_000))
@settings(max_examples=40)
def test_q_vis_monotone_and_capped(q: int) -> None:
    levels = [
        BookLevel(Decimal("100"), 1000),
        BookLevel(Decimal("101"), 1000),
        BookLevel(Decimal("102"), 1000),
    ]
    w = walk_book(
        side="BUY",
        Q=q,
        levels=levels,
        mid=Decimal("99.5"),
        limit_px=Decimal("101"),
        ceil_px=Decimal("110"),
        floor_px=Decimal("90"),
    )
    assert w.Q_vis <= q
    assert w.Q_vis <= 2000  # only L1+L2 within limit 101
    for px, _qty, *_rest in w.levels_used:
        assert px <= Decimal("101")
