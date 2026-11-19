"""Scratch-DB helpers — unit tests must never mutate the named dev DB."""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.engine.url import make_url

DEV_DB_NAME = "undercurrent"
SCRATCH_DB_NAME = "undercurrent_test"


def database_name(url: str) -> str:
    return make_url(url).database or ""


def rewrite_database_url(url: str, database: str) -> str:
    return make_url(url).set(database=database).render_as_string(hide_password=False)


def assert_not_dev_database(conn: Connection) -> None:
    """Raise if connected to the named dev DB (same spirit as portfolio_reset)."""
    name = conn.execute(text("SELECT current_database()")).scalar()
    if str(name) == DEV_DB_NAME:
        msg = (
            f"refusing to mutate database '{DEV_DB_NAME}' (dev DB). "
            f"Use {SCRATCH_DB_NAME} / a scratch DB for tests."
        )
        raise RuntimeError(msg)


def scratch_engine() -> Engine:
    """Engine bound to ``undercurrent_test`` (never ``undercurrent``).

    Rewrites DATABASE_URL / settings URL. Skips if scratch DB is unreachable.
    """
    from undercurrent.common.settings import Settings

    base = Settings().database_url
    if database_name(base) == DEV_DB_NAME:
        url = rewrite_database_url(base, SCRATCH_DB_NAME)
    else:
        url = base
    if database_name(url) == DEV_DB_NAME:
        pytest.skip(f"refusing scratch_engine on {DEV_DB_NAME}")
    eng = create_engine(url, pool_pre_ping=True)
    try:
        with eng.connect() as conn:
            assert_not_dev_database(conn)
            conn.execute(text("SELECT 1"))
    except Exception as exc:  # noqa: BLE001
        eng.dispose()
        pytest.skip(f"scratch DB unavailable: {exc}")
    return eng


def scratch_conn_fixture() -> Iterator[Connection]:
    """Yield a connection on undercurrent_test; skip if missing."""
    previous = os.environ.get("DATABASE_URL")
    eng = scratch_engine()
    # Point settings at scratch for any nested make_engine() calls
    os.environ["DATABASE_URL"] = str(eng.url)
    try:
        with eng.begin() as conn:
            assert_not_dev_database(conn)
            yield conn
    finally:
        eng.dispose()
        if previous is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = previous
