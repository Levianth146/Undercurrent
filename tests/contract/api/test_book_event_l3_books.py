"""GET /v1/book/events/{id} returns non-empty L3 before/after books for known PULLs."""

from __future__ import annotations

import pytest
from sqlalchemy import text

from undercurrent.store.db import make_engine


def _pull_id(session_date: str, symbol: str, net_cancel: int) -> int | None:
    from undercurrent.execution.integrity import active_engine_config_hash

    eng = make_engine()
    chash = active_engine_config_hash()
    with eng.connect() as conn:
        row = conn.execute(
            text(
                """
                SELECT event_id
                FROM analytics.book_event
                WHERE session_date = CAST(:d AS date)
                  AND kind = 'PULL' AND symbol = :s
                  AND config_hash = :h
                  AND (details->>'net_cancel')::bigint = :nc
                ORDER BY event_id
                LIMIT 1
                """
            ),
            {"d": session_date, "s": symbol, "nc": net_cancel, "h": chash},
        ).first()
    return int(row[0]) if row else None


def _assert_book_sides(book: dict) -> None:
    bid = book.get("bid") or []
    ask = book.get("ask") or []
    assert len(bid) >= 1 and len(ask) >= 1, f"empty L3 book: {book}"
    for lv in list(bid)[:3] + list(ask)[:3]:
        assert lv.get("px") is not None
        assert lv.get("qty") is not None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("session_date", "symbol", "net_cancel", "price", "wall_t0", "after_qty"),
    [
        ("2026-11-16", "VIC", 6700, "248300", 6900, 200),
        ("2026-11-20", "VIC", 18600, "240700", 22900, None),
    ],
)
async def test_book_event_l3_books_non_empty(
    api_client,
    session_date: str,
    symbol: str,
    net_cancel: int,
    price: str,
    wall_t0: int,
    after_qty: int | None,
) -> None:
    eid = _pull_id(session_date, symbol, net_cancel)
    if eid is None:
        pytest.skip(f"no PULL {symbol} nc={net_cancel} on {session_date}")

    r = await api_client.get(f"/v1/book/events/{eid}")
    assert r.status_code == 200, r.text
    data = r.json().get("data") or {}
    assert data.get("symbol") == symbol
    assert data.get("kind") == "PULL"
    before = data.get("book_before") or {}
    after = data.get("book_after") or {}
    _assert_book_sides(before)
    _assert_book_sides(after)

    details = data.get("details") or {}
    assert int(details.get("net_cancel") or 0) == net_cancel
    assert int(details.get("wall_qty_t0") or 0) == wall_t0

    # Highlighted pull price present on ask or bid before
    def _has_px(side: list, want: str) -> int | None:
        for lv in side:
            if str(lv.get("px")).startswith(want) or str(lv.get("px")) == want:
                return int(lv.get("qty") or 0)
        return None

    px_before = _has_px(before.get("ask") or [], price) or _has_px(
        before.get("bid") or [], price
    )
    assert px_before is not None, f"price {price} missing in before book"
    assert px_before == wall_t0
    if after_qty is not None:
        px_after = _has_px(after.get("ask") or [], price) or _has_px(
            after.get("bid") or [], price
        )
        assert px_after == after_qty
