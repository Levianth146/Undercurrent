"""Cycle skips non-trading days (bronze on Saturday → SKIPPED_NON_TRADING)."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from undercurrent.cycle.runner import _trading_dates


def test_trading_dates_skips_saturday(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bronze = tmp_path / "bronze"
    sat = date(2026, 11, 15)  # Saturday
    mon = date(2026, 11, 16)
    (bronze / sat.isoformat()).mkdir(parents=True)
    (bronze / mon.isoformat()).mkdir(parents=True)

    import undercurrent.market_rules as mr

    monkeypatch.setattr(mr, "is_trading_day", lambda d, config=None: d.weekday() < 5)

    trading, skipped = _trading_dates(sat, mon, bronze_root=bronze)
    assert sat in skipped
    assert mon in trading
    assert sat not in trading
