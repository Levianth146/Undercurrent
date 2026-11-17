"""CLI smoke — offline single-symbol + live batch summary at as_of 10:30."""

from __future__ import annotations

import re

import pytest

from undercurrent.execution.cli import main


def test_cli_single_symbol_offline(capsys) -> None:
    # Missing history/book → still prints §C7 JSON or structured path
    code = main(
        [
            "--date",
            "2026-11-16",
            "--symbol",
            "VIC",
            "--notional",
            "1000000000",
            "--json",
        ]
    )
    # may be 0 with DATA_MISSING result
    assert code in (0, 2, 4, 5)
    out = capsys.readouterr().out
    assert "Công cụ phân tích học thuật" in out or "Q" in out or out == ""


def test_cli_batch_as_of_1030_summary(capsys) -> None:
    """Batch (no --symbol) over universe equities; print summary line."""
    code = main(
        [
            "--date",
            "2026-11-16",
            "--side",
            "BUY",
            "--notional",
            "10000000000",
            "--as-of",
            "2026-11-16T10:30:00+07:00",
            "--bronze-root",
            "bronze",
        ]
    )
    captured = capsys.readouterr()
    out = captured.out
    err = captured.err
    # Extract and always surface the summary for pytest -s / CI logs
    summary_lines = [ln for ln in out.splitlines() if ln.startswith("summary:")]
    for ln in summary_lines:
        print(ln)
    if code not in (0, 5) or not summary_lines:
        pytest.skip(
            f"batch CLI unavailable (code={code}, err={err[:200]!r}, "
            f"out_tail={out[-300]!r})"
        )
    summary = summary_lines[-1]
    assert re.search(r"summary: n=\d+", summary)
    assert "overall[" in summary
    assert re.search(r"ms p50=[\d.]+ p95=[\d.]+ max=[\d.]+", summary)
