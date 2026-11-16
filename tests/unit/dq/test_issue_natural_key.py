"""Issue.session_date required; batch collapse merges aggregates / raises otherwise."""

from __future__ import annotations

from datetime import date

import pytest

from undercurrent.dq.types import Issue
from undercurrent.store.repositories import _merge_same_key_issues


def test_issue_rejects_none_session_date() -> None:
    with pytest.raises(ValueError, match="session_date"):
        Issue(
            issue_type="X",
            severity="INFO",
            session_date=None,  # type: ignore[arg-type]
        )


def test_merge_phase_mismatch_keeps_all_transitions() -> None:
    a = Issue(
        issue_type="PHASE_MISMATCH",
        severity="INFO",
        session_date=date(2026, 11, 16),
        symbol="HOSE",
        source="aggregate",
        details={
            "transitions": [
                {
                    "from_status": "ATO",
                    "to_status": "ATO",
                    "clock_phase": "CONT_AM",
                    "lag_s": 61.0,
                    "at": "2026-11-16T10:01:01+07:00",
                }
            ]
        },
    )
    b = Issue(
        issue_type="PHASE_MISMATCH",
        severity="INFO",
        session_date=date(2026, 11, 16),
        symbol="HOSE",
        source="aggregate",
        details={
            "transitions": [
                {
                    "from_status": "ATO",
                    "to_status": "ATO",
                    "clock_phase": "CONT_AM",
                    "lag_s": 62.0,
                    "at": "2026-11-16T10:31:01+07:00",
                }
            ]
        },
    )
    m = _merge_same_key_issues(a, b)
    assert len(m.details["transitions"]) == 2


def test_merge_non_aggregate_diverging_details_raises() -> None:
    a = Issue(
        issue_type="CUSTOM",
        severity="INFO",
        session_date=date(2026, 11, 16),
        symbol="HPG",
        details={"x": 1},
    )
    b = Issue(
        issue_type="CUSTOM",
        severity="INFO",
        session_date=date(2026, 11, 16),
        symbol="HPG",
        details={"x": 2},
    )
    with pytest.raises(ValueError, match="conflicting dq_issue"):
        _merge_same_key_issues(a, b)
