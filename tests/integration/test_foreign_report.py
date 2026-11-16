"""F004 foreign_report CLI contract smoke (no DB required for argparse)."""

from __future__ import annotations

import pytest

from undercurrent.analytics.foreign_report import DISCLAIMER, FIXED_TIMES, _parse_args


def test_cli_requires_date() -> None:
    with pytest.raises(SystemExit):
        _parse_args([])


def test_fixed_times_and_disclaimer() -> None:
    assert FIXED_TIMES == ("09:30", "10:30", "11:25", "13:30", "14:25")
    assert "không phải khuyến nghị" in DISCLAIMER


def test_cli_parses() -> None:
    args = _parse_args(["--date", "2026-11-16", "--at", "10:30"])
    assert args.date == "2026-11-16"
    assert args.at == "10:30"
