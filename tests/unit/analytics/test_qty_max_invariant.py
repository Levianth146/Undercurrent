"""FORMULAS §B8 qty integrity — stored qty ≤ max displayed over lookback."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from undercurrent.analytics.book import BookSide
from undercurrent.engine.book_integrity_module import BookIntegrityModule, SymbolBState


def test_recent_max_qty_and_cap() -> None:
    st = SymbolBState()
    t0 = datetime(2026, 11, 23, 2, 16, 0, tzinfo=UTC)
    # Frame 1–3: max at 130400 is 5200
    for i, q in enumerate((5200, 5200, 2700)):
        st.recent_top3_qty.append(
            (t0 + timedelta(milliseconds=i * 100), BookSide.BID, 130400.0, q)
        )
    mx = BookIntegrityModule._recent_max_qty(
        st, side=BookSide.BID, price=130400.0, lookback=32
    )
    assert mx == 5200
    assert (
        BookIntegrityModule._cap_qty(
            st, side=BookSide.BID, price=130400.0, qty=10_400, lookback=32
        )
        == 5200
    )


def test_continuous_ge_age_survives_small_qty_change() -> None:
    st = SymbolBState()
    t0 = datetime(2026, 11, 23, 4, 16, 50, tzinfo=UTC)
    need = 80_000
    st.level_ge_qty_since[(BookSide.ASK, 60600.0, need)] = t0
    t1 = t0 + timedelta(seconds=10)
    # qty moved 228200 → 208200; both ≥ need — age clock must still pass
    assert BookIntegrityModule._continuous_ge_age_ok(
        st,
        side=BookSide.ASK,
        price=60600.0,
        need_qty=need,
        at=t1,
        age_need=1.0,
    )
