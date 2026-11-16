"""Schema migration smoke against undercurrent_test (never the dev DB)."""

from __future__ import annotations

import pytest
from sqlalchemy import text
from sqlalchemy.engine import Engine
from tests.integration.conftest import TEST_DB_NAME, database_name


@pytest.mark.usefixtures("test_database")
def test_schema_has_ts_source_and_foreign_net(db_engine: Engine, test_database: str) -> None:
    assert database_name(test_database) == TEST_DB_NAME
    with db_engine.connect() as conn:
        cols = {
            r[0]
            for r in conn.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_schema='mkt' AND table_name='quote_snapshot'"
                )
            )
        }
        assert "ts_source" in cols
        assert "bronze_ref" in cols
        dcols = {
            r[0]
            for r in conn.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_schema='ref' AND table_name='daily_bar'"
                )
            )
        }
        assert "foreign_net_val" in dcols
        assert "meta" in dcols
        # Safety: connected DB must be the test database
        current = conn.execute(text("SELECT current_database()")).scalar_one()
        assert current == TEST_DB_NAME
