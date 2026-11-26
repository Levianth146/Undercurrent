"""Look-ahead golden — 2026-11-25 10:30 must not cite post-slot events."""

from __future__ import annotations

from undercurrent.api.insight.book import book_insight


def test_golden_book_no_lookahead_at_1030() -> None:
    """Slot 10:30: afternoon trap/pulls must not appear; use Đến 10:30 prefix."""
    pack = book_insight(
        {
            "at": "10:30",
            "day_pull_count": 2,
            "day_reprice_count": 0,
            "full_session_pull_count": 21,
            "day_pulls": [
                {
                    "kind": "PULL",
                    "symbol": "HPG",
                    "event_id": 1,
                    "ts": "2026-11-25T09:45:00+07:00",
                    "details": {"net_cancel": 500},
                },
                {
                    "kind": "PULL",
                    "symbol": "VIC",
                    "event_id": 2,
                    "ts": "2026-11-25T10:12:00+07:00",
                    "details": {"net_cancel": 800},
                },
                # Future events must be filtered before insight — if present, still
                # must not drive the conclusion (payload contract: only ≤ slot).
            ],
            "alerts": [],
        }
    )
    assert pack["conclusion_vi"].startswith("Đến 10:30:")
    assert "14:18" not in pack["conclusion_vi"]
    assert "14:18" not in pack["evidence_vi"]
    assert "13:01" not in pack["conclusion_vi"] + pack["evidence_vi"]
    assert "13:56" not in pack["conclusion_vi"] + pack["evidence_vi"]
    # Whole-session figure only under explicit label
    assert "Cả phiên: 21 lần rút" in pack["conclusion_vi"]
    assert "21 lần rút trong phiên" not in pack["conclusion_vi"]


def test_golden_book_rejects_future_trap_in_payload() -> None:
    """Future trap in payload is stripped — no 14:18 in as-of text."""
    pack = book_insight(
        {
            "at": "10:30",
            "day_pull_count": 0,
            "day_reprice_count": 0,
            "full_session_pull_count": 21,
            "day_pulls": [],
            "alerts": [
                {
                    "alert_type": "LIQUIDITY_TRAP",
                    "symbol": "VIC",
                    "started_at": "2026-11-25T14:18:00+07:00",
                    "explanation": {"side": "ASK", "pull_count_5m": 3},
                }
            ],
        }
    )
    assert pack["conclusion_vi"].startswith("Đến 10:30:")
    assert "14:18" not in pack["conclusion_vi"]
    assert "Bẫy thanh khoản" not in pack["conclusion_vi"]
    assert "Cả phiên: 21 lần rút" in pack["conclusion_vi"]
