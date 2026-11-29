"""SQLAlchemy engine helpers."""

from __future__ import annotations

from typing import Any

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

from undercurrent.common.settings import get_settings


def make_engine(url: str | None = None, **pool: Any) -> Engine:
    return create_engine(url or get_settings().database_url, pool_pre_ping=True, **pool)
