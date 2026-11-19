"""F006: τ median in book report is 2 decimal places."""

from __future__ import annotations

from undercurrent.analytics.book_report import render_markdown


def test_tau_median_two_decimal_places() -> None:
    md = render_markdown(
        session_date="2026-11-19",
        rankings={"09:30": []},
        warm=[],
        validated=[],
        pulls=[],
        day_rows=[
            {
                "symbol": "MCH",
                "thin": 0,
                "tau_med": 7.859785000000001,
                "ambiguous": 0,
                "pulls": 0,
            }
        ],
        pull_diagnostics=[],
    )
    assert "| MCH | 0 | 7.86 | 0 | 0 |" in md
    assert "7.859785" not in md
