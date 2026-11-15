from __future__ import annotations

from datetime import date
from pathlib import Path

from undercurrent.collector.ssi_report import JumpAnomaly, OverlapClass, render_report, write_report


def test_report_sections(tmp_path: Path) -> None:
    body = render_report(
        run_date=date(2026, 11, 17),
        universe_origins={"AAA": {"SSI"}},
        neo_message="NEO universe list unavailable in bronze",
        diffs={"ssi_only": ["AAA"]},
        sessions_per_symbol={"AAA": 5},
        missing={"AAA": [date(2026, 1, 5)]},
        overlaps=[
            OverlapClass(symbol="AAA", session_date=date(2026, 1, 2), status="IDENTICAL")
        ],
        jumps=[
            JumpAnomaly(
                symbol="AAA",
                session_date=date(2026, 1, 3),
                ret=0.09,
                band=0.075,
                exchange="HOSE",
            )
        ],
        suspicious=["AAA 2026-01-04: zero volume"],
        failures=[],
        empty_windows=["XYZ 2026-01-01:2026-01-30"],
        run_symbols=["AAA"],
        pre_listing={"AAA": []},
    )
    assert "## Scope" in body
    assert "This run: AAA" in body
    assert "## PRE_LISTING" in body
    assert "NEO universe list unavailable in bronze" in body
    assert "IDENTICAL" in body
    assert "JUMP_EXCEEDS_BAND" in body
    assert "EMPTY_WINDOW" in body
    assert "XYZ 2026-01-01:2026-01-30" in body
    path = write_report(tmp_path / "backfill-2026-11-17-1430.md", body)
    assert path.is_file()
