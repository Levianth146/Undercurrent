"""Session DB fixture: create undercurrent_test, migrate, drop — never touch dev DB."""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.engine.url import make_url

_BASE_TEST_DB = "undercurrent_test"
_ADMIN_DB_NAME = "postgres"


def _test_db_name(worker_id: str) -> str:
    """Per-xdist-worker database so parallel integration suites do not collide."""
    if worker_id in ("master", ""):
        return _BASE_TEST_DB
    return f"{_BASE_TEST_DB}_{worker_id}"


# Back-compat alias (serial default name); parallel workers use a suffix.
TEST_DB_NAME = _BASE_TEST_DB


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


def _clear_settings_cache() -> None:
    from undercurrent.common import settings as settings_mod

    getter = getattr(settings_mod, "get_settings", None)
    clear = getattr(getter, "cache_clear", None) if getter is not None else None
    if callable(clear):
        clear()


@pytest.fixture(scope="session")
def _itest_db_url(worker_id: str) -> Iterator[str]:
    """Provision per-worker test DB + migrate; do **not** leave DATABASE_URL set.

    Leaving DATABASE_URL on the test DB for the whole session poisoned contract /
    e2e tests under serial ``pytest --testmon`` (same process).
    """
    dbname = _test_db_name(worker_id)
    try:
        base = _base_server_url()
    except Exception as exc:  # noqa: BLE001 — skip if settings unusable
        pytest.skip(f"cannot load DATABASE_URL for itest: {exc}")

    admin_url = rewrite_database_url(base, _ADMIN_DB_NAME)
    test_url = rewrite_database_url(base, dbname)
    assert database_name(test_url) == dbname
    assert database_name(test_url) != "undercurrent"
    assert database_name(test_url).startswith(_BASE_TEST_DB)

    admin = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception as exc:  # noqa: BLE001 — compose db may be down
        admin.dispose()
        pytest.skip(f"postgres unavailable for itest: {exc}")

    _terminate_and_drop(admin, dbname)
    _create_database(admin, dbname)

    previous = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = test_url
    try:
        _alembic_upgrade()
        assert database_name(os.environ["DATABASE_URL"]) == dbname
    finally:
        # Restore immediately so non-integration tests keep the live DB URL.
        if previous is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = previous
        _clear_settings_cache()

    try:
        yield test_url
    finally:
        try:
            _terminate_and_drop(admin, dbname)
        finally:
            admin.dispose()


@pytest.fixture
def test_database(_itest_db_url: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    """Point DATABASE_URL at the itest DB for **this test only**."""
    monkeypatch.setenv("DATABASE_URL", _itest_db_url)
    _clear_settings_cache()
    try:
        yield _itest_db_url
    finally:
        _clear_settings_cache()


@pytest.fixture(scope="session")
def db_engine(_itest_db_url: str) -> Iterator[Engine]:
    """SQLAlchemy engine bound to the per-worker test database only."""
    assert database_name(_itest_db_url).startswith(_BASE_TEST_DB)
    eng = create_engine(_itest_db_url, pool_pre_ping=True)
    try:
        yield eng
    finally:
        eng.dispose()
