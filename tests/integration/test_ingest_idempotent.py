"""Idempotent ingest — writes only to undercurrent_test, never the dev DB."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import Engine
from tests.integration.conftest import TEST_DB_NAME, database_name

from undercurrent.common.settings import get_settings
from undercurrent.store.ingest import run_ingest

SLICE = Path("tests/fixtures/neo/bronze_slice_2026-11-16")


def test_reingest_no_new_quotes(db_engine: Engine, test_database: str) -> None:
    assert database_name(test_database) == TEST_DB_NAME
    assert database_name(get_settings().database_url) == TEST_DB_NAME
    with db_engine.connect() as conn:
        assert conn.execute(text("SELECT current_database()")).scalar_one() == TEST_DB_NAME

    run_ingest(session_date="2026-11-16", bronze_root=SLICE)
    with db_engine.connect() as conn:
        before = int(conn.execute(text("SELECT count(*) FROM mkt.quote_snapshot")).scalar_one())
    assert before > 0
    run_ingest(session_date="2026-11-16", bronze_root=SLICE)
    with db_engine.connect() as conn:
        after = int(conn.execute(text("SELECT count(*) FROM mkt.quote_snapshot")).scalar_one())
    assert after == before
