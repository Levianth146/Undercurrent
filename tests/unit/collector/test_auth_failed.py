from datetime import datetime

from undercurrent.collector.dq_sink import DqIssue, DqSink
from undercurrent.collector.health import CollectorHealthSnapshot, evaluate_exit_code
from undercurrent.common.clock import HCM, session_date_of


def test_auth_failed_issue_and_unhealthy() -> None:
    dq = DqSink()
    ts = datetime(2026, 11, 17, 9, 0, tzinfo=HCM)
    dq.emit(
        DqIssue(
            code="AUTH_FAILED",
            ts=ts,
            session_date=session_date_of(ts),
            severity="error",
            detail={"reason": "forbidden"},
        )
    )
    assert dq.issues[0].code == "AUTH_FAILED"
    snap = CollectorHealthSnapshot(
        ts=ts,
        auth_ok=False,
        streaming=False,
        last_recv_ts=None,
        msg_per_min=0,
        equity_coverage_pct=0,
        futures_path="unknown",
        last_dq_codes=["AUTH_FAILED"],
    )
    assert evaluate_exit_code(snap.to_dict(), cont=True) == 1
