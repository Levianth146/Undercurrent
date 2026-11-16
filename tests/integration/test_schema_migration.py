"""Schema migration smoke — skipped without Docker/DATABASE_URL reachable."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("psycopg")

RUN = os.environ.get("UNDERCURRENT_ITEST") == "1"


@pytest.mark.skipif(not RUN, reason="Set UNDERCURRENT_ITEST=1 with docker compose db up")
def test_schema_has_ts_source_and_foreign_net() -> None:
    from sqlalchemy import create_engine, text

    from undercurrent.common.settings import get_settings

    eng = create_engine(get_settings().database_url)
    with eng.connect() as conn:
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
