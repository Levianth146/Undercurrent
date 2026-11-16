"""Session DB fixture: create undercurrent_test, migrate, drop — never touch dev DB."""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.engine.url import make_url

TEST_DB_NAME = "undercurrent_test"
_ADMIN_DB_NAME = "postgres"


def rewrite_database_url(url: str, database: str) -> str:
    """Return ``url`` with the database name replaced (keeps user/password/host)."""
    return make_url(url).set(database=database).render_as_string(hide_password=False)


def database_name(url: str) -> str:
    return make_url(url).database or ""


def _base_server_url() -> str:
    """Credentials/host from settings/.env — database name is ignored (rewritten)."""
    from undercurrent.common.settings import Settings

    return Settings().database_url


def _terminate_and_drop(admin: Engine, dbname: str) -> None:
    with admin.connect() as conn:
        conn.execute(
            text(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                "WHERE datname = :db AND pid <> pg_backend_pid()"
            ),
            {"db": dbname},
        )
        conn.execute(text(f'DROP DATABASE IF EXISTS "{dbname}"'))


def _create_database(admin: Engine, dbname: str) -> None:
    with admin.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{dbname}"'))


def _alembic_upgrade() -> None:
    from alembic import command
    from alembic.config import Config

    cfg = Config("alembic.ini")
    command.upgrade(cfg, "head")


@pytest.fixture(scope="session")
def test_database() -> Iterator[str]:
    """Create ``undercurrent_test``, point DATABASE_URL at it, migrate, drop on teardown.

    Integration tests must request this fixture (or ``db_engine``). The env var is set
    only for the test process; the dev database name ``undercurrent`` is never targeted.
    """
    try:
        base = _base_server_url()
    except Exception as exc:  # noqa: BLE001 — skip if settings unusable
        pytest.skip(f"cannot load DATABASE_URL for itest: {exc}")

    admin_url = rewrite_database_url(base, _ADMIN_DB_NAME)
    test_url = rewrite_database_url(base, TEST_DB_NAME)
    assert database_name(test_url) == TEST_DB_NAME
    assert database_name(test_url) != "undercurrent"

    admin = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception as exc:  # noqa: BLE001 — compose db may be down
        admin.dispose()
        pytest.skip(f"postgres unavailable for itest: {exc}")

    _terminate_and_drop(admin, TEST_DB_NAME)
    _create_database(admin, TEST_DB_NAME)

    previous = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = test_url
    try:
        _alembic_upgrade()
        # Confirm we did not migrate the wrong database
        assert database_name(os.environ["DATABASE_URL"]) == TEST_DB_NAME
        yield test_url
    finally:
        if previous is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = previous
        try:
            _terminate_and_drop(admin, TEST_DB_NAME)
        finally:
            admin.dispose()


@pytest.fixture(scope="session")
def db_engine(test_database: str) -> Iterator[Engine]:
    """SQLAlchemy engine bound to ``undercurrent_test`` only."""
    assert database_name(test_database) == TEST_DB_NAME
    eng = create_engine(test_database, pool_pre_ping=True)
    try:
        yield eng
    finally:
        eng.dispose()
