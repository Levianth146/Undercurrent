"""ADV20/σ window: no lookahead; fingerprint changes when in-window bars change."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import text
from tests.helpers.db_scratch import assert_not_dev_database, scratch_engine

from undercurrent.normalize.models import DailyBar
from undercurrent.ops.fingerprints import adv_sigma_window_hash
from undercurrent.ops.stage_run import upsert_stage_run
from undercurrent.store.repositories import (
    ensure_instrument,
    load_sigma_d_by_symbol,
    upsert_daily_bars,
)

_SYM = "ZZSIG"
_D = date(2026, 11, 18)


def _bar(session_date: date, *, close: str = "10000", volume: int = 1_000_000) -> DailyBar:
    return DailyBar(
        symbol=_SYM,
        session_date=session_date,
        provider="SSI",
        open_px=Decimal(close),
        high_px=Decimal(close),
        low_px=Decimal(close),
        close_px=Decimal(close),
        volume=volume,
        value_vnd=Decimal(close) * volume,
        foreign_buy_val=None,
        foreign_sell_val=None,
        foreign_net_val=None,
        meta={},
    )


def _cleanup(conn) -> None:  # noqa: ANN001
    assert_not_dev_database(conn)
    conn.execute(
        text("DELETE FROM ref.daily_bar WHERE symbol = :s AND provider = 'SSI'"),
        {"s": _SYM},
    )
    conn.execute(
        text(
            "DELETE FROM ops.stage_run WHERE stage = 'engine' AND session_date = :d"
        ),
        {"d": _D},
    )
    conn.execute(text("DELETE FROM ref.instrument WHERE symbol = :s"), {"s": _SYM})


@pytest.fixture
def db_conn():
    eng = scratch_engine()
    try:
        with eng.begin() as conn:
            _cleanup(conn)
            ensure_instrument(conn, _SYM, "HOSE", "EQUITY")
            yield conn
            _cleanup(conn)
    finally:
        eng.dispose()


def test_sigma_window_ignores_bars_on_and_after_session(db_conn) -> None:
    """FORMULAS σ_d: session D uses only daily bars with date < D."""
    prior = [_bar(_D - timedelta(days=i + 1), close=str(10_000 + i * 100)) for i in range(25)]
    upsert_daily_bars(db_conn, prior)
    base = load_sigma_d_by_symbol(db_conn, session_date=_D, symbols=[_SYM])
    assert _SYM in base
    h_before = adv_sigma_window_hash(db_conn, session_date=_D, symbols=[_SYM])

    upsert_daily_bars(
        db_conn,
        [
            _bar(_D, close="99999"),  # same session — must not enter window
            _bar(_D + timedelta(days=1), close="88888"),  # future — must not enter
        ],
    )
    after = load_sigma_d_by_symbol(db_conn, session_date=_D, symbols=[_SYM])
    assert after[_SYM] == base[_SYM]
    assert adv_sigma_window_hash(db_conn, session_date=_D, symbols=[_SYM]) == h_before


def test_adv_sigma_window_hash_changes_when_in_window_bar_appears(db_conn) -> None:
    """Presence of a bar with date < D must change adv_sigma_window_hash(D)."""
    prior = [_bar(_D - timedelta(days=i + 2), close=str(10_000 + i * 50)) for i in range(20)]
    upsert_daily_bars(db_conn, prior)
    h_before = adv_sigma_window_hash(db_conn, session_date=_D, symbols=[_SYM])

    upsert_daily_bars(db_conn, [_bar(_D - timedelta(days=1), close="12345", volume=42)])
    h_after = adv_sigma_window_hash(db_conn, session_date=_D, symbols=[_SYM])
    assert h_after != h_before

    # Value change inside the window also dirties the hash.
    upsert_daily_bars(db_conn, [_bar(_D - timedelta(days=1), close="12346", volume=42)])
    h_changed = adv_sigma_window_hash(db_conn, session_date=_D, symbols=[_SYM])
    assert h_changed != h_after


def test_upsert_ssi_daily_bar_marks_engine_dirty_from_next_session(db_conn) -> None:
    """SSI bar for D-1 must dirty engine stage_run for sessions >= D."""
    ts = datetime(2026, 11, 18, 9, 0, tzinfo=UTC)
    upsert_stage_run(
        db_conn,
        session_date=_D,
        stage="engine",
        input_fingerprint="sha256:lockfp",
        output_hashes={},
        status="ok",
        started_at=ts,
        finished_at=ts,
    )
    upsert_daily_bars(db_conn, [_bar(_D - timedelta(days=1), close="15000")])
    row = db_conn.execute(
        text(
            """
            SELECT input_fingerprint, status FROM ops.stage_run
            WHERE session_date = :d AND stage = 'engine'
            """
        ),
        {"d": _D},
    ).mappings().one()
    assert str(row["input_fingerprint"]).startswith("DIRTY:")
    assert row["status"] == "skipped"


def test_identical_ssi_upsert_marks_nothing(db_conn) -> None:
    """Re-upserting identical SSI bars must not dirty engine stage_run."""
    ts = datetime(2026, 11, 18, 9, 0, tzinfo=UTC)
    bar = _bar(_D - timedelta(days=1), close="15000")
    upsert_daily_bars(db_conn, [bar])
    upsert_stage_run(
        db_conn,
        session_date=_D,
        stage="engine",
        input_fingerprint="sha256:clean",
        output_hashes={},
        status="ok",
        started_at=ts,
        finished_at=ts,
    )
    upsert_daily_bars(db_conn, [bar])  # identical
    row = db_conn.execute(
        text(
            """
            SELECT input_fingerprint, status FROM ops.stage_run
            WHERE session_date = :d AND stage = 'engine'
            """
        ),
        {"d": _D},
    ).mappings().one()
    assert row["input_fingerprint"] == "sha256:clean"
    assert row["status"] == "ok"


def test_changed_close_marks_from_min_plus_one(db_conn) -> None:
    """Changing one close_px dirties from that bar's date + 1."""
    ts = datetime(2026, 11, 18, 9, 0, tzinfo=UTC)
    d_bar = _D - timedelta(days=1)
    upsert_daily_bars(db_conn, [_bar(d_bar, close="15000")])
    for d in (_D, _D + timedelta(days=1)):
        upsert_stage_run(
            db_conn,
            session_date=d,
            stage="engine",
            input_fingerprint=f"sha256:{d.isoformat()}",
            output_hashes={},
            status="ok",
            started_at=ts,
            finished_at=ts,
        )
    upsert_daily_bars(db_conn, [_bar(d_bar, close="15001")])
    for d in (_D, _D + timedelta(days=1)):
        row = db_conn.execute(
            text(
                """
                SELECT input_fingerprint, status FROM ops.stage_run
                WHERE session_date = :d AND stage = 'engine'
                """
            ),
            {"d": d},
        ).mappings().one()
        assert str(row["input_fingerprint"]).startswith("DIRTY:"), d
        assert row["status"] == "skipped"
