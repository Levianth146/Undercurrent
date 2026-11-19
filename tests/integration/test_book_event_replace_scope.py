"""Replace scope for book_event is (session_date, config_hash) — not run_id."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest
from sqlalchemy import text
from sqlalchemy.engine import Engine

from undercurrent.store.repositories import replace_book_events_for_config


@pytest.mark.integration
def test_two_engine_runs_one_run_id_per_config(db_engine: Engine) -> None:
    """Two writes with different run_id (git_sha) → exactly one run_id remains."""
    d = date(2099, 1, 15)
    chash = "testhash_replace_scope_book"
    with db_engine.begin() as conn:
        conn.execute(
            text("DELETE FROM analytics.book_event WHERE session_date = :d"),
            {"d": d},
        )
        row = {
            "ts": datetime(2099, 1, 15, 2, 30, tzinfo=UTC),
            "symbol": "VIC",
            "kind": "PULL",
            "side": "BID",
            "price": 10000,
            "qty": 100,
            "details": {"t0": "x"},
            "session_date": d,
            "config_hash": chash,
            "run_id": "REPLAY-2099-01-15-aaaa-111",
        }
        replace_book_events_for_config(
            conn,
            session_date=d,
            config_hash=chash,
            run_id="REPLAY-2099-01-15-aaaa-111",
            rows=[row],
        )
        row2 = {**row, "run_id": "REPLAY-2099-01-15-bbbb-222", "qty": 200}
        replace_book_events_for_config(
            conn,
            session_date=d,
            config_hash=chash,
            run_id="REPLAY-2099-01-15-bbbb-222",
            rows=[row2],
        )
        runs = conn.execute(
            text(
                """
                SELECT run_id, count(*) AS n, max(qty) AS qty
                FROM analytics.book_event
                WHERE session_date = :d AND config_hash = :h
                GROUP BY run_id
                """
            ),
            {"d": d, "h": chash},
        ).mappings().all()
        conn.execute(
            text("DELETE FROM analytics.book_event WHERE session_date = :d"),
            {"d": d},
        )

    assert len(runs) == 1
    assert runs[0]["run_id"] == "REPLAY-2099-01-15-bbbb-222"
    assert int(runs[0]["n"]) == 1
    assert int(runs[0]["qty"]) == 200
