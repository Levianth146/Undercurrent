from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from undercurrent.dq.checks.core import effective_phase, update_market_session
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
    issues = update_market_session(
        market="HOSE", status="ATO", ts=t0 + timedelta(seconds=61), state=state
    )
    assert any(i.issue_type == "PHASE_MISMATCH" for i in issues)
