"""Daily universe refresh — futures roll 41I1GB000 → 41I1GC000 on 2026-11-20."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from zoneinfo import ZoneInfo

from undercurrent.collector.universe import (
    FutureContract,
    WatchedUniverse,
    diff_universe,
    pick_front_next_futures,
)

HCM = ZoneInfo("Asia/Ho_Chi_Minh")
FIXTURE = Path("tests/fixtures/neo/fu_stock_detail.json")


def test_futures_roll_on_2026_11_20() -> None:
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    # On 2026-11-19, GB is still valid (lastTradingDate 19/11/2026)
    before = pick_front_next_futures(payload, today=date(2026, 11, 19))
    assert before[0].code == "41I1GB000"
    # On 2026-11-20, GB expired → front is GC
    after = pick_front_next_futures(payload, today=date(2026, 11, 20))
    assert after[0].code == "41I1GC000"
    assert "41I1GB000" not in [c.code for c in after]


def test_diff_universe_reports_added_removed() -> None:
    old = WatchedUniverse(
        equities=["HPG", "VPB"],
        futures=[FutureContract("41I1GB000", date(2026, 11, 19))],
    )
    new = WatchedUniverse(
        equities=["HPG", "FPT"],
        futures=[FutureContract("41I1GC000", date(2026, 12, 17))],
    )
    d = diff_universe(old, new)
    assert set(d["equities_added"]) == {"FPT"}
    assert set(d["equities_removed"]) == {"VPB"}
    assert set(d["futures_added"]) == {"41I1GC000"}
    assert set(d["futures_removed"]) == {"41I1GB000"}
