"""DQ issue types for F002."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Literal

Severity = Literal["INFO", "WARN", "ERROR"]


@dataclass
class Issue:
    issue_type: str
    severity: Severity
    symbol: str | None = None
    session_date: date | None = None
    provider: str | None = None
    data_ts: datetime | None = None
    details: dict[str, Any] = field(default_factory=dict)
    run_id: str | None = None
    source: str = "pipeline"
