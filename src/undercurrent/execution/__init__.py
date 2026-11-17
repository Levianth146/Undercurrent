"""Module C — pre-trade impact & limit gate (FORMULAS §C)."""

from undercurrent.execution.pretrade import (
    PretradeError,
    PretradeResult,
    pretrade,
    record,
    validate_request,
)

__all__ = [
    "PretradeError",
    "PretradeResult",
    "pretrade",
    "record",
    "validate_request",
]
