from __future__ import annotations

from datetime import date

from undercurrent.dq.checks.core import check_stale_regress, finalize_stale_regress_issues
from undercurrent.dq.state import IngestState


def test_stale_regress_deterministic() -> None:
    state = IngestState()
    d = date(2026, 11, 16)
    assert (
        check_stale_regress(
            symbol="FPT", session_date=d, cum_vol=100, bronze_file="a", seq=1, state=state
        )
        is False
    )
    assert (
        check_stale_regress(
            symbol="FPT", session_date=d, cum_vol=150, bronze_file="a", seq=2, state=state
        )
        is False
    )
    assert (
        check_stale_regress(
            symbol="FPT", session_date=d, cum_vol=120, bronze_file="a", seq=3, state=state
        )
        is True
    )
    assert state.max_cum_vol["FPT"] == 150
    assert state.stale_regress == 1

    state2 = IngestState()
    for vol, seq in [(100, 1), (150, 2), (120, 3)]:
        check_stale_regress(
            symbol="FPT", session_date=d, cum_vol=vol, bronze_file="a", seq=seq, state=state2
        )
    assert state2.stale_regress == 1


def test_stale_regress_aggregated_one_issue_per_symbol() -> None:
    """Review fix #8: one STALE_REGRESS issue per symbol with count/min/max/20 samples."""
    state = IngestState()
    d = date(2026, 11, 16)
    # max climbs 100→200; then 150 and 100 regress (deltas 50 and 100)
    vols = [100, 200, 150, 100]
    for i, v in enumerate(vols):
        check_stale_regress(
            symbol="AAA", session_date=d, cum_vol=v, bronze_file="f.jsonl", seq=i, state=state
        )
    # Give a large frame total so share stays below WARN threshold (INFO default).
    from undercurrent.dq.state import DupStats

    state.dup_stats["AAA"] = DupStats(total=10_000, suppressed=0)
    issues = finalize_stale_regress_issues(state, session_date=d, warn_share=0.10)
    assert len(issues) == 1
    iss = issues[0]
    assert iss.issue_type == "STALE_REGRESS"
    assert iss.severity == "INFO"
    assert iss.symbol == "AAA"
    assert iss.details["count"] == 2
    assert iss.details["min_delta"] == 50
    assert iss.details["max_delta"] == 100
    assert len(iss.details["samples"]) == 2
    assert iss.details["samples"][0] == {
        "bronze_file": "f.jsonl",
        "seq": 2,
        "seen_max": 200,
        "frame_value": 150,
    }
