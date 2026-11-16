from __future__ import annotations

from datetime import date

from undercurrent.dq.checks.core import check_stale_regress
from undercurrent.dq.state import IngestState


def test_stale_regress_deterministic() -> None:
    state = IngestState()
    d = date(2026, 11, 16)
    assert check_stale_regress(
        symbol="FPT", session_date=d, cum_vol=100, bronze_file="a", seq=1, state=state
    ) == []
    assert check_stale_regress(
        symbol="FPT", session_date=d, cum_vol=150, bronze_file="a", seq=2, state=state
    ) == []
    issues = check_stale_regress(
        symbol="FPT", session_date=d, cum_vol=120, bronze_file="a", seq=3, state=state
    )
    assert len(issues) == 1
    assert issues[0].issue_type == "STALE_REGRESS"
    assert issues[0].details["seen_max"] == 150
    assert issues[0].details["frame_value"] == 120
    # max unchanged after regress
    assert state.max_cum_vol["FPT"] == 150

    # replay same sequence → same flags
    state2 = IngestState()
    for vol, seq in [(100, 1), (150, 2), (120, 3)]:
        check_stale_regress(
            symbol="FPT", session_date=d, cum_vol=vol, bronze_file="a", seq=seq, state=state2
        )
    assert state2.stale_regress == 1
