"""DQ issue types for F002."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Literal

Severity = Literal["INFO", "WARN", "ERROR"]

# Types that may legally collide in one batch (merged / last-wins).
AGGREGATE_ISSUE_TYPES = frozenset(
    {
        "PHASE_MISMATCH",
        "PIPELINE_STATS",
        "MALFORMED",
        "DUPLICATE_SUPPRESSED",
        "STALE_REGRESS",
        "UNSUPPORTED_TOPIC",
        "FOREIGN_SEED_LATE",
    }
)


@dataclass
class Issue:
    issue_type: str
    severity: Severity
    session_date: date
    symbol: str | None = None
    provider: str | None = None
    data_ts: datetime | None = None
    details: dict[str, Any] = field(default_factory=dict)
    run_id: str | None = None
    source: str = "pipeline"

    def __post_init__(self) -> None:
        if self.session_date is None:
            msg = "Issue.session_date is required (natural key)"
            raise ValueError(msg)
