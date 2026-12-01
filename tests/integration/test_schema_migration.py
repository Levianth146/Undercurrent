"""Schema migration smoke against undercurrent_test (never the dev DB)."""

from __future__ import annotations

import pytest
from sqlalchemy import text
from sqlalchemy.engine import Engine
from tests.integration.conftest import database_name


@pytest.mark.usefixtures("test_database")
def test_schema_has_ts_source_and_foreign_net(db_engine: Engine, test_database: str) -> None:
    assert database_name(test_database).startswith("undercurrent_test")
    assert database_name(test_database) != "undercurrent"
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
        assert str(current).startswith("undercurrent_test")


@pytest.mark.usefixtures("test_database")
def test_schema_f003_bar_config_hash_and_dq_source(db_engine: Engine, test_database: str) -> None:
    assert database_name(test_database).startswith("undercurrent_test")
    assert database_name(test_database) != "undercurrent"
    with db_engine.connect() as conn:
        bcols = {
            r[0]
            for r in conn.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_schema='analytics' AND table_name='bar'"
                )
            )
        }
        assert "config_hash" in bcols
        assert "open_interest" in bcols
        dcols = {
            r[0]
            for r in conn.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_schema='ops' AND table_name='dq_issue'"
                )
            )
        }
        assert "source" in dcols
        idx = {
            r[0]
            for r in conn.execute(
                text(
                    "SELECT indexname FROM pg_indexes "
                    "WHERE schemaname='ops' AND tablename='dq_issue'"
                )
            )
        }
        assert "uq_dq_issue_natural" in idx
        nn = conn.execute(
            text(
                "SELECT is_nullable FROM information_schema.columns "
                "WHERE table_schema='ops' AND table_name='dq_issue' "
                "AND column_name='session_date'"
            )
        ).scalar_one()
        assert nn == "NO"
        pk = conn.execute(
            text(
                "SELECT a.attname FROM pg_index i "
                "JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = ANY(i.indkey) "
                "WHERE i.indrelid = 'analytics.bar'::regclass AND i.indisprimary "
                "ORDER BY a.attnum"
            )
        ).fetchall()
        pk_names = {r[0] for r in pk}
        assert "config_hash" in pk_names


@pytest.mark.usefixtures("test_database")
def test_schema_f004_metric_alert_config_hash(db_engine: Engine, test_database: str) -> None:
    assert database_name(test_database).startswith("undercurrent_test")
    assert database_name(test_database) != "undercurrent"
    with db_engine.connect() as conn:
        mcols = {
            r[0]
            for r in conn.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_schema='analytics' AND table_name='metric'"
                )
            )
        }
        assert "config_hash" in mcols
        acols = {
            r[0]
            for r in conn.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_schema='analytics' AND table_name='alert'"
                )
            )
        }
        assert "config_hash" in acols
        assert "ended_at" in acols
        assert "parent_alert_id" in acols
        pk = conn.execute(
            text(
                "SELECT a.attname FROM pg_index i "
                "JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = ANY(i.indkey) "
                "WHERE i.indrelid = 'analytics.metric'::regclass AND i.indisprimary "
                "ORDER BY a.attnum"
            )
        ).fetchall()
        assert "config_hash" in {r[0] for r in pk}


@pytest.mark.usefixtures("test_database")
def test_schema_f005_book_event_and_alert_side(db_engine: Engine, test_database: str) -> None:
    """F005: book_event partition cols + alert.side UNIQUE NULLS NOT DISTINCT."""
    assert database_name(test_database).startswith("undercurrent_test")
    assert database_name(test_database) != "undercurrent"
    with db_engine.connect() as conn:
        becols = {
            r[0]
            for r in conn.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_schema='analytics' AND table_name='book_event'"
                )
            )
        }
        assert "session_date" in becols
        assert "config_hash" in becols
        assert "run_id" in becols
        acols = {
            r[0]
            for r in conn.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_schema='analytics' AND table_name='alert'"
                )
            )
        }
        assert "side" in acols
        # UNIQUE NULLS NOT DISTINCT (run_id, symbol, alert_type, side, ts, config_hash)
        uq = conn.execute(
            text(
                """
                SELECT c.conname, pg_get_constraintdef(c.oid)
                FROM pg_constraint c
                JOIN pg_class t ON c.conrelid = t.oid
                JOIN pg_namespace n ON t.relnamespace = n.oid
                WHERE n.nspname = 'analytics' AND t.relname = 'alert'
                  AND c.contype = 'u'
                """
            )
        ).fetchall()
        defs = " ".join(str(r[1]).upper() for r in uq)
        assert "SIDE" in defs
        assert "NULLS NOT DISTINCT" in defs or "NULLS NOT DISTINCT" in defs.replace(
            "  ", " "
        )


@pytest.mark.usefixtures("test_database")
def test_schema_f007_sim_fill_config_hash(db_engine: Engine, test_database: str) -> None:
    """F007: sim_fill.config_hash for REPLAY replace-per-config."""
    assert database_name(test_database).startswith("undercurrent_test")
    assert database_name(test_database) != "undercurrent"
    with db_engine.connect() as conn:
        cols = {
            r[0]
            for r in conn.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_schema='exec' AND table_name='sim_fill'"
                )
            )
        }
        assert "config_hash" in cols


@pytest.mark.usefixtures("test_database")
def test_schema_quote_session_date_index(db_engine: Engine, test_database: str) -> None:
    """/v1/dq/{date} filters quotes by session_date, which is not the partition column."""
    assert database_name(test_database).startswith("undercurrent_test")
    with db_engine.connect() as conn:
        indexdef = conn.execute(
            text(
                "SELECT indexdef FROM pg_indexes WHERE schemaname='mkt' "
                "AND tablename='quote_snapshot' AND indexname='ix_quote_day_cover'"
            )
        ).scalar_one_or_none()
    assert indexdef is not None
    assert "(session_date, symbol, exchange_ts) INCLUDE (recv_ts, ts_source)" in indexdef


@pytest.mark.usefixtures("test_database")
def test_schema_future_session_date_index(db_engine: Engine, test_database: str) -> None:
    """/v1/market/{date} filters futures by session_date, which is not the partition column."""
    assert database_name(test_database).startswith("undercurrent_test")
    with db_engine.connect() as conn:
        indexdef = conn.execute(
            text(
                "SELECT indexdef FROM pg_indexes WHERE schemaname='deriv' "
                "AND tablename='future_snapshot' AND indexname='ix_future_day_cover'"
            )
        ).scalar_one_or_none()
    assert indexdef is not None
    assert "(session_date, symbol, exchange_ts) INCLUDE (last_px)" in indexdef
