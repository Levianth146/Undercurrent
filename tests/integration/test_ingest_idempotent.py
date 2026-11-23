"""Idempotent ingest — writes only to undercurrent_test, never the dev DB."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import Engine
from tests.integration.conftest import database_name

from undercurrent.common.settings import get_settings
from undercurrent.store.ingest import run_ingest

SLICE = Path("tests/fixtures/neo/bronze_slice_2026-11-16")


def test_reingest_no_new_quotes(db_engine: Engine, test_database: str) -> None:
    assert database_name(test_database).startswith("undercurrent_test")
    assert database_name(test_database) != "undercurrent"
    assert database_name(get_settings().database_url).startswith("undercurrent_test")
    with db_engine.connect() as conn:
        cur = str(conn.execute(text("SELECT current_database()")).scalar_one())
        assert cur.startswith("undercurrent_test")

    run_ingest(session_date="2026-11-16", bronze_root=SLICE)
    with db_engine.connect() as conn:
        before = int(conn.execute(text("SELECT count(*) FROM mkt.quote_snapshot")).scalar_one())
    assert before > 0
    run_ingest(session_date="2026-11-16", bronze_root=SLICE)
    with db_engine.connect() as conn:
        after = int(conn.execute(text("SELECT count(*) FROM mkt.quote_snapshot")).scalar_one())
    assert after == before


def test_reingest_dq_issue_count_stable(db_engine: Engine, test_database: str) -> None:
    """Re-ingest fixture slice twice → identical dq_issue count; PHASE_MISMATCH dated."""
    assert database_name(test_database).startswith("undercurrent_test")
    assert database_name(test_database) != "undercurrent"
    run_ingest(session_date="2026-11-16", bronze_root=SLICE)
    with db_engine.connect() as conn:
        n1 = int(
            conn.execute(
                text("SELECT count(*) FROM ops.dq_issue WHERE session_date = :d"),
                {"d": "2026-11-16"},
            ).scalar_one()
        )
        null_pm = int(
            conn.execute(
                text(
                    "SELECT count(*) FROM ops.dq_issue "
                    "WHERE issue_type = 'PHASE_MISMATCH' AND session_date IS NULL"
                )
            ).scalar_one()
        )
        pm = conn.execute(
            text(
                "SELECT symbol, session_date, details FROM ops.dq_issue "
                "WHERE session_date = :d AND issue_type = 'PHASE_MISMATCH'"
            ),
            {"d": "2026-11-16"},
        ).mappings().all()
    assert n1 > 0
    assert null_pm == 0
    for row in pm:
        assert row["session_date"] is not None
        assert row["symbol"] in {"HOSE", "FU", "HNX"}
        det = row["details"] or {}
        assert "transitions" in det

    run_ingest(session_date="2026-11-16", bronze_root=SLICE)
    with db_engine.connect() as conn:
        n2 = int(
            conn.execute(
                text("SELECT count(*) FROM ops.dq_issue WHERE session_date = :d"),
                {"d": "2026-11-16"},
            ).scalar_one()
        )
    assert n2 == n1
