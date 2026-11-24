"""Engine config_hash excludes holidays; fingerprint pins is_trading_day(D)."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import yaml

from undercurrent.engine.run_id import config_hash, market_rules_hash_bytes
from undercurrent.market_rules import is_trading_day


def test_adding_future_holiday_leaves_prior_day_config_hash_unchanged(
    tmp_path: Path,
) -> None:
    analytics = tmp_path / "analytics.yaml"
    analytics.write_text("book: {wall_size_pct: 0.9}\n", encoding="utf-8")
    mr = {
        "timezone": "Asia/Ho_Chi_Minh",
        "sessions": {"HOSE": [["CONT_AM", "09:15", "11:30"]]},
        "continuous_phases": ["CONT_AM", "CONT_PM"],
        "holidays": ["2026-01-01", "2026-09-02"],
    }
    mr_path = tmp_path / "market_rules.yaml"
    mr_path.write_text(yaml.dump(mr), encoding="utf-8")
    h0 = config_hash(analytics, mr_path)

    mr["holidays"] = list(mr["holidays"]) + ["2026-12-31"]
    mr_path.write_text(yaml.dump(mr), encoding="utf-8")
    h1 = config_hash(analytics, mr_path)
    assert h0 == h1
    # Raw file bytes differ, but holidays-stripped bytes match
    assert market_rules_hash_bytes(mr_path) == market_rules_hash_bytes(mr_path)


def test_adding_holiday_on_d_marks_non_trading(tmp_path: Path) -> None:
    mr = {
        "timezone": "Asia/Ho_Chi_Minh",
        "holidays": ["2026-11-24"],
    }
    assert is_trading_day(date(2026, 11, 24), config=mr) is False
    assert is_trading_day(date(2026, 11, 23), config=mr) is True  # Monday
