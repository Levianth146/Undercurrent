from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from undercurrent.dq.checks.core import (
    effective_phase,
    finalize_phase_mismatch_issues,
    update_market_session,
)
from undercurrent.dq.state import IngestState

HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def test_phase_prefers_market_session() -> None:
    state = IngestState()
    ts = datetime(2026, 11, 16, 10, 0, tzinfo=HCM)
    update_market_session(market="HOSE", status="ATO", ts=ts, state=state)
    assert effective_phase(market="HOSE", ts=ts, state=state) == "ATO"


def test_phase_mismatch_after_60s() -> None:
    state = IngestState()
    t0 = datetime(2026, 11, 16, 10, 0, tzinfo=HCM)
    # neo ATO while clock says CONT_AM
    update_market_session(market="HOSE", status="ATO", ts=t0, state=state)
    update_market_session(
        market="HOSE", status="ATO", ts=t0 + timedelta(seconds=61), state=state
    )
    issues = finalize_phase_mismatch_issues(state)
    assert len(issues) == 1
    iss = issues[0]
    assert iss.issue_type == "PHASE_MISMATCH"
    assert iss.session_date.isoformat() == "2026-11-16"
    assert iss.symbol == "HOSE"
    assert "transitions" in iss.details
    assert len(iss.details["transitions"]) == 1
    tr = iss.details["transitions"][0]
    assert tr["clock_phase"] == "CONT_AM"
    assert tr["to_status"] == "ATO"
    assert tr["lag_s"] == 61.0


def test_phase_mismatch_aggregates_transitions_same_market() -> None:
    state = IngestState()
    t0 = datetime(2026, 11, 16, 10, 0, tzinfo=HCM)
    update_market_session(market="HOSE", status="ATO", ts=t0, state=state)
    update_market_session(
        market="HOSE", status="ATO", ts=t0 + timedelta(seconds=61), state=state
    )
    # second mismatch window later in the day
    t1 = t0 + timedelta(minutes=30)
    update_market_session(market="HOSE", status="ATO", ts=t1, state=state)
    update_market_session(
        market="HOSE", status="ATO", ts=t1 + timedelta(seconds=61), state=state
    )
    issues = finalize_phase_mismatch_issues(state)
    assert len(issues) == 1
    assert len(issues[0].details["transitions"]) == 2
