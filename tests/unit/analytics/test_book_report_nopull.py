"""Report explains 0 pulls with wall-candidate counts."""

from __future__ import annotations

from undercurrent.analytics.book_report import render_markdown


def test_zero_pull_section_prints_why() -> None:
    md = render_markdown(
        session_date="2026-11-16",
        rankings={"09:30": []},
        warm=[],
        validated=[],
        pulls=[],
        day_rows=[],
        pull_diagnostics=[
            {
                "symbol": "HPG",
                "pulls_bid": 0,
                "pulls_ask": 0,
                "wall_candidates_bid": 0,
                "wall_candidates_ask": 3,
                "why_bid": "no baseline yet",
                "why_ask": "walls seen but none cancelled",
            }
        ],
    )
    assert "Vì sao không có pull" in md
    assert "no baseline yet" in md
    assert "walls seen but none cancelled" in md
    assert "HPG" in md
