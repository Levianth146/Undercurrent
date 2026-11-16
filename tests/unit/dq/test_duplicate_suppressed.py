from __future__ import annotations

from datetime import date

from undercurrent.dq.checks.core import check_duplicate_payload, finalize_duplicate_issues
from undercurrent.dq.state import IngestState


def test_consecutive_identical_suppressed() -> None:
    state = IngestState()
    h = b"\x01" * 32
    assert check_duplicate_payload(symbol="FPT", payload_hash=h, state=state) is False
    assert check_duplicate_payload(symbol="FPT", payload_hash=h, state=state) is True
    assert check_duplicate_payload(symbol="FPT", payload_hash=b"\x02" * 32, state=state) is False
    issues = finalize_duplicate_issues(state, session_date=date(2026, 11, 16), phase_hint="CONT_AM")
    assert len(issues) == 1
    assert issues[0].issue_type == "DUPLICATE_SUPPRESSED"
    assert issues[0].details["suppressed"] == 1
    assert issues[0].severity == "INFO"
