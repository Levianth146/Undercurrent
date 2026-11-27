"""Dirty marking follows the engine's σ/ADV input window, not "any change since date X".

Regression for the 2026-11-27 cycle: SSI rewrote FPT bars (2025-10-24..30 and
2026-11-20..26) and filled foreign_* on 11-26. Every engine day 16..26/11 was marked
dirty, although 16..20/11 had unchanged inputs.

Invariant: an engine day is marked iff its ``adv_sigma_window_hash`` changed.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine
from tests.helpers.db_scratch import assert_not_dev_database

from undercurrent.normalize.models import DailyBar
from undercurrent.ops.fingerprints import adv_sigma_window_hash
from undercurrent.ops.stage_run import upsert_stage_run
from undercurrent.store.repositories import ensure_instrument, upsert_daily_bars

_SYM = "ZZWIN"
_IDX = "ZZIDX"
# Far from other tests' stage_run dates (one itest DB per xdist worker).
_BASE = date(2031, 3, 1)
# 70 consecutive daily bars: _day(0) .. _day(69). Calendar gaps are irrelevant here.
_N = 70
# Engine sessions: inside the history, just after it, and one later.
_SESSIONS = tuple(_BASE + timedelta(days=i) for i in (65, 68, 70, 71))


def _day(i: int) -> date:
    return _BASE + timedelta(days=i)


def _bar(i: int, *, symbol: str = _SYM, provider: str = "SSI", **over: Any) -> DailyBar:
    px = Decimal(10_000 + i)
    fields: dict[str, Any] = {
        "open_px": px,
        "high_px": px,
        "low_px": px,
        "close_px": px,
        "volume": 1_000,
        "value_vnd": px * 1_000,
        "foreign_buy_val": Decimal(0),
        "foreign_sell_val": Decimal(0),
        "foreign_net_val": Decimal(0),
        "meta": {"foreign_buy_vol": 0, "foreign_sell_vol": 0},
    }
    fields.update(over)
    return DailyBar(symbol=symbol, session_date=_day(i), provider=provider, **fields)


def _cleanup(conn: Connection) -> None:
    assert_not_dev_database(conn)
    for sym in (_SYM, _IDX):
        conn.execute(text("DELETE FROM ref.daily_bar WHERE symbol = :s"), {"s": sym})
        conn.execute(text("DELETE FROM ref.instrument WHERE symbol = :s"), {"s": sym})
    conn.execute(
        text("DELETE FROM ops.stage_run WHERE session_date = ANY(:ds)"),
        {"ds": list(_SESSIONS)},
    )


def _reset_clean(conn: Connection) -> None:
    ts = datetime(2031, 6, 1, tzinfo=UTC)
    for d in _SESSIONS:
        upsert_stage_run(
            conn,
            session_date=d,
            stage="engine",
            input_fingerprint=f"sha256:{d.isoformat()}",
            output_hashes={},
            status="ok",
            started_at=ts,
            finished_at=ts,
        )


@pytest.fixture
def db_conn(db_engine: Engine) -> Iterator[Connection]:
    with db_engine.begin() as conn:
        _cleanup(conn)
        ensure_instrument(conn, _SYM, "HOSE", "EQUITY")
        ensure_instrument(conn, _IDX, "INDEX", "INDEX")
        upsert_daily_bars(conn, [_bar(i) for i in range(_N)])
        _reset_clean(conn)
        yield conn
        _cleanup(conn)


def _dirty(conn: Connection) -> set[date]:
    rows = conn.execute(
        text(
            """
            SELECT session_date FROM ops.stage_run
            WHERE stage = 'engine' AND session_date = ANY(:ds)
              AND input_fingerprint LIKE 'DIRTY:%' AND status = 'skipped'
            """
        ),
        {"ds": list(_SESSIONS)},
    ).fetchall()
    return {r[0] for r in rows}


def _hashes(conn: Connection) -> dict[date, str]:
    return {d: adv_sigma_window_hash(conn, session_date=d, symbols=[_SYM]) for d in _SESSIONS}


def _upsert_and_compare(conn: Connection, bars: list[DailyBar]) -> set[date]:
    """Upsert; assert marked days == days whose window hash changed; return them."""
    before = _hashes(conn)
    upsert_daily_bars(conn, bars)
    after = _hashes(conn)
    changed = {d for d in _SESSIONS if before[d] != after[d]}
    assert _dirty(conn) == changed
    return changed


def _stored(conn: Connection, i: int) -> Any:
    return conn.execute(
        text(
            """
            SELECT open_px, close_px, foreign_buy_val, meta FROM ref.daily_bar
            WHERE symbol = :s AND session_date = :d AND provider = 'SSI'
            """
        ),
        {"s": _SYM, "d": _day(i)},
    ).one()


def test_non_feeding_columns_are_stored_but_dirty_nothing(db_conn) -> None:
    """GAS/HPG 2026-11-26: foreign_* and meta filled in later. OHL is not an input either."""
    new = _bar(
        69,
        open_px=Decimal(1),
        high_px=Decimal(99_999),
        low_px=Decimal(1),
        foreign_buy_val=Decimal(27_074_930_000),
        foreign_sell_val=Decimal(31_289_140_000),
        foreign_net_val=Decimal(-4_214_210_000),
        meta={"foreign_buy_vol": 393_900, "foreign_sell_vol": 457_700},
    )
    assert _upsert_and_compare(db_conn, [new]) == set()
    row = _stored(db_conn, 69)
    assert row.open_px == Decimal(1)
    assert row.foreign_buy_val == Decimal(27_074_930_000)
    assert row.meta["foreign_buy_vol"] == 393_900


@pytest.mark.parametrize(
    "over",
    [{"close_px": Decimal(12_345)}, {"volume": 7}, {"value_vnd": Decimal(7)}],
    ids=["close_px", "volume", "value_vnd"],
)
def test_each_feeding_column_dirties_only_later_sessions(db_conn, over) -> None:
    """Bar 68 feeds sessions after day 68 only (strictly-before window)."""
    changed = _upsert_and_compare(db_conn, [_bar(68, **over)])
    assert changed == {_day(70), _day(71)}


@pytest.mark.parametrize(
    ("bar_i", "expected"),
    [
        # Window = latest 61 bars with date < S. For S=day 70 that is bars 9..69.
        # bar 9 is the oldest one in S=70's window.
        (9, {65, 68, 70, 71}),
        (8, {65, 68}),
        # For S=65 the window is bars 4..64; bar 3 is 62nd latest → nothing at all.
        (4, {65}),
        (3, set()),
    ],
)
def test_window_boundary_is_61_bars(db_conn, bar_i, expected) -> None:
    changed = _upsert_and_compare(db_conn, [_bar(bar_i, close_px=Decimal(12_345))])
    assert changed == {_day(i) for i in expected}


def test_mixed_old_and_recent_changes_like_2026_11_27(db_conn) -> None:
    """One batch: a very old rewrite, a recent rewrite, and a foreign-only fill."""
    changed = _upsert_and_compare(
        db_conn,
        [
            _bar(0, close_px=Decimal(9_000)),  # outside every window
            _bar(68, close_px=Decimal(9_000)),  # feeds 70, 71
            _bar(64, foreign_buy_val=Decimal(5)),  # not an input
        ],
    )
    assert changed == {_day(70), _day(71)}


def test_new_bar_dirties_sessions_whose_window_it_enters(db_conn) -> None:
    changed = _upsert_and_compare(db_conn, [_bar(70)])
    assert changed == {_day(71)}


def test_identical_reupsert_with_excess_decimals_dirties_nothing(db_conn) -> None:
    """SSI sends 3 decimals (84757.789); the column keeps 2. Re-upsert is not a change."""
    bar = _bar(69, close_px=Decimal("84757.789"), open_px=Decimal("82415.455"))
    upsert_daily_bars(db_conn, [bar])
    _reset_clean(db_conn)
    assert upsert_daily_bars(db_conn, [bar]) == 0
    assert _dirty(db_conn) == set()
    # Sub-scale difference rounds to the same stored value.
    assert _upsert_and_compare(db_conn, [bar.model_copy(
        update={"close_px": Decimal("84757.7901")}
    )]) == set()


def test_index_and_non_ssi_bars_do_not_dirty(db_conn) -> None:
    """σ is loaded from SSI bars of equity symbols only."""
    upsert_daily_bars(db_conn, [_bar(69, symbol=_IDX)])
    upsert_daily_bars(db_conn, [_bar(69, symbol=_IDX, close_px=Decimal(1))])
    upsert_daily_bars(db_conn, [_bar(69, provider="NEO")])
    assert _dirty(db_conn) == set()
