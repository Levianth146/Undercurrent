"""Track COPY → executemany fallbacks (must be zero on the dev schema)."""

from __future__ import annotations

import logging
from typing import Any

_log = logging.getLogger("undercurrent.copy")

_fallbacks: list[dict[str, Any]] = []


def reset_copy_fallbacks() -> None:
    _fallbacks.clear()


def note_copy_fallback(table: str, exc: BaseException) -> None:
    """Log WARNING and record a fallback event for --profile / tests."""
    _log.warning("COPY fallback table=%s exc=%s: %s", table, type(exc).__name__, exc)
    print(f"WARNING: COPY fallback table={table} exc={type(exc).__name__}: {exc}")
    _fallbacks.append({"table": table, "exc_type": type(exc).__name__, "exc": str(exc)})


def copy_fallback_count() -> int:
    return len(_fallbacks)


def copy_fallback_events() -> list[dict[str, Any]]:
    return list(_fallbacks)
