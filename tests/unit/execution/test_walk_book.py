"""FORMULAS §C2 — walk_book."""

from decimal import Decimal

from undercurrent.execution.impact import BookLevel, walk_book


def _vic_asks() -> list[BookLevel]:
    return [
        BookLevel(Decimal("248100"), 200),
        BookLevel(Decimal("248200"), 400),
        BookLevel(Decimal("248300"), 6900),
    ]


def test_vic_visible_walk() -> None:
    mid = (Decimal("248000") + Decimal("248100")) / 2
    w = walk_book(
        side="BUY",
        Q=40300,
        levels=_vic_asks(),
        mid=mid,
        limit_px=None,
        ceil_px=Decimal("270000"),
        floor_px=Decimal("230000"),
    )
    assert w.Q_vis == 7500
    assert abs(w.pct_vis - 7500 / 40300) < 1e-9
    assert w.VWAP_vis is not None
    assert w.VWAP_vis == Decimal("1862170000") / Decimal(7500)


def test_empty_side() -> None:
    w = walk_book(
        side="BUY",
        Q=1000,
        levels=[],
        mid=Decimal("100"),
        limit_px=None,
        ceil_px=None,
        floor_px=None,
    )
    assert w.Q_vis == 0
    assert w.VWAP_vis is None


def test_stop_at_limit() -> None:
    w = walk_book(
        side="BUY",
        Q=10000,
        levels=_vic_asks(),
        mid=Decimal("248050"),
        limit_px=Decimal("248100"),
        ceil_px=None,
        floor_px=None,
    )
    assert w.Q_vis == 200
