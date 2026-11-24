"""DQ issue sink for collector (F001 codes)."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Literal

Severity = Literal["info", "warn", "error"]
DqCode = Literal[
    "SUB_MISSING",
    "FUT_STREAM_MISSING",
    "GAP",
    "STREAM_STALE",
    "RATE_LIMITED",
    "PEEK_FAIL",
    "AUTH_FAILED",
    "AUTH_REFRESH_FAILED",
    "AUTH_EXPIRY_MISMATCH",
    "REST_ERROR",
    "UNIVERSE_EMPTY_REJECTED",
]


@dataclass
class DqIssue:
    code: DqCode
    ts: datetime
    session_date: date
    severity: Severity
    symbol_or_key: str | None = None
    detail: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["ts"] = self.ts.isoformat()
        d["session_date"] = self.session_date.isoformat()
        return d


class DqSink:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path else None
        self.issues: list[DqIssue] = []

    def emit(self, issue: DqIssue) -> None:
        self.issues.append(issue)
        if self.path is None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(issue.to_dict(), ensure_ascii=False) + "\n")

    def recent_codes(self, n: int = 10) -> list[str]:
        return [i.code for i in self.issues[-n:]]
