"""STALE_REGRESS severity: INFO by default; WARN on share / FEED_GAP."""

from __future__ import annotations

from datetime import date

from undercurrent.dq.checks.core import finalize_stale_regress_issues, stale_regress_severity
from undercurrent.dq.state import DupStats, IngestState, RegressStats


def test_severity_info_below_share() -> None:
    assert (
        stale_regress_severity(
            count=100, frames_total=10_000, warn_share=0.10, overlaps_feed_gap=False
        )
        == "INFO"
    )


def test_severity_warn_above_share() -> None:
    assert (
        stale_regress_severity(
            count=2000, frames_total=10_000, warn_share=0.10, overlaps_feed_gap=False
        )
        == "WARN"
    )


def test_severity_warn_on_feed_gap_even_if_share_low() -> None:
    assert (
        stale_regress_severity(
            count=1, frames_total=10_000, warn_share=0.10, overlaps_feed_gap=True
        )
        == "WARN"
    )


def test_finalize_default_info_with_dup_totals() -> None:
    state = IngestState()
    d = date(2026, 11, 16)
    state.dup_stats["FPT"] = DupStats(total=10_000, suppressed=100)
    stats = RegressStats()
    stats.count = 100  # share 0.01
    stats.min_delta = 1
    stats.max_delta = 5
    state.regress_stats["FPT"] = stats
    issues = finalize_stale_regress_issues(state, session_date=d, warn_share=0.10)
    assert len(issues) == 1
    assert issues[0].severity == "INFO"
    assert issues[0].details["share"] == 0.01
    assert issues[0].details["frames_total"] == 10_000


def test_finalize_warn_when_share_high() -> None:
    state = IngestState()
    d = date(2026, 11, 16)
    state.dup_stats["AAA"] = DupStats(total=100, suppressed=0)
    stats = RegressStats()
    stats.count = 20  # 0.20 > 0.10
    stats.min_delta = 1
    stats.max_delta = 2
    state.regress_stats["AAA"] = stats
    issues = finalize_stale_regress_issues(state, session_date=d, warn_share=0.10)
    assert issues[0].severity == "WARN"


def test_finalize_warn_when_feed_gap_symbol() -> None:
    state = IngestState()
    d = date(2026, 11, 16)
    state.dup_stats["VIC"] = DupStats(total=10_000, suppressed=0)
    stats = RegressStats()
    stats.count = 1
    stats.min_delta = 10
    stats.max_delta = 10
    state.regress_stats["VIC"] = stats
    issues = finalize_stale_regress_issues(
        state, session_date=d, warn_share=0.10, feed_gap_symbols={"VIC"}
    )
    assert issues[0].severity == "WARN"
    assert issues[0].details["overlaps_feed_gap"] is True
