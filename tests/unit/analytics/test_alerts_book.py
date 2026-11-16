"""Module B AlertExplanation / TrapExplanation wording — contracts/alert-explanation.md."""

from __future__ import annotations

from undercurrent.analytics.alerts import (
    ACADEMIC_DISCLAIMER_VI,
    LIQUIDITY_TRAP,
    TRAP_WORDING_VI,
    TrapExplanation,
)


def test_trap_explanation_required_fields_and_wording() -> None:
    exp = TrapExplanation(
        side="BID",
        z_cr=3.2,
        pull_count_5m=2,
        pull_event_ids=[10, 11],
        thin_book_opposite=True,
        tau_lb=95.0,
        tau_censor="CENSORED_CAP",
        tau_pct90=80.0,
        baseline_n=40,
        baseline_window="slot_prior_sessions",
        data_time_hcm="2026-11-16T10:05:00+07:00",
        quality_flags=["PRICE_LIMIT_LEVEL"],
        warmup=[],
        opposite_alert_id=99,
    )
    dumped = exp.model_dump()
    assert dumped["side"] == "BID"
    assert dumped["source"] == "NEO"
    assert dumped["wording"] == TRAP_WORDING_VI
    assert dumped["wording"] == "dấu hiệu thanh khoản ảo"
    assert dumped["disclaimer"] == ACADEMIC_DISCLAIMER_VI
    assert "spoof" not in dumped["wording"].lower()
    assert "thao túng" not in dumped["wording"].lower()
    assert "spoof" not in dumped["disclaimer"].lower()
    assert LIQUIDITY_TRAP == "LIQUIDITY_TRAP"


def test_side_casing_bid_ask_upper() -> None:
    for side in ("BID", "ASK"):
        exp = TrapExplanation(
            side=side,
            z_cr=None,
            pull_count_5m=0,
            pull_event_ids=[],
            thin_book_opposite=False,
            tau_lb=None,
            tau_censor=None,
            tau_pct90=None,
            baseline_n=0,
            baseline_window="WARMUP_SAME_SESSION",
            data_time_hcm="2026-11-16T09:30:00+07:00",
            warmup=["WARMUP_SAME_SESSION"],
        )
        assert exp.side == side
