"""bars-v2 acceptance on real raw data (FORMULAS §0.4a). Slow: full sessions.

Per day and symbol, for 15 s and 60 s bars: Σ bar flows == change of the exchange running
totals, (last value in continuous trading) − (value when the market's continuous trading
opened, or the first value seen). Bars come from the real engine (dry run, bars only).
The expected side reads only raw exchange values at those two points; it does not use
the high-water logic under test, so a stale boundary frame would show as a mismatch.

    scripts/heavy.sh uv run pytest -m slow tests/integration/test_bar_flow_acceptance.py -s
"""

from __future__ import annotations

import json
import os
from collections import defaultdict
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from undercurrent.engine import main as engine
from undercurrent.market_rules.rules import is_continuous_phase, load_market_rules, session_phase_at
from undercurrent.store.accepted_cache import is_cache_valid, iter_accepted_snapshots
from undercurrent.store.pipeline import run_pipeline

BRONZE = Path("bronze")
DAYS = [f"2026-11-{d:02d}" for d in (16, 17, 18, 19, 20, 23, 25, 26, 27)]
FRONT = "41I1GB000"
# raw counter → bar column
COLUMNS = {"vol": "vol", "val": "val", "f_buy": "f_buy_vol", "f_sell": "f_sell_vol"}
SECONDS = (15, 60)


class RawTotals:
    """Exchange running totals at the two boundaries, per (symbol, counter)."""

    def __init__(self) -> None:
        self.rules = load_market_rules("configs/market_rules.yaml")
        self.opened: set[str] = set()
        self.start: dict[tuple[str, str], float] = {}
        self.end: dict[tuple[str, str], float] = {}

    def take(self, *, quote: Any = None, foreign: Any = None, future: Any = None, **_: Any) -> None:
        for obj, market in ((quote, "HOSE"), (future, "FU")):
            if obj is None:
                continue
            phase = session_phase_at(market, obj.recv_ts, config=self.rules) or ""
            cont = is_continuous_phase(phase, config=self.rules)
            if cont:
                self.opened.add(market)
            values = {
                "vol": obj.cum_vol,
                "val": None if obj.cum_val is None else float(obj.cum_val),
                "f_buy": getattr(foreign, "cum_buy_vol", None),
                "f_sell": getattr(foreign, "cum_sell_vol", None),
            }
            for name, value in values.items():
                if value is None:
                    continue
                key = (obj.symbol, name)
                if market not in self.opened or key not in self.start:
                    self.start[key] = value
                if cont:
                    self.end[key] = value

    def change(self, key: tuple[str, str]) -> float:
        return self.end[key] - self.start[key] if key in self.end else 0.0


def _stream(day: str, take: Callable[..., None]) -> None:
    if is_cache_valid(BRONZE, day, provider="NEO"):
        for _ts, quote, foreign, future in iter_accepted_snapshots(day):
            take(quote=quote, foreign=foreign, future=future)
    else:
        run_pipeline(session_date=day, bronze_root=BRONZE, provider="NEO", dry_run=True,
                     on_accepted=take)


@pytest.mark.slow
@pytest.mark.integration
@pytest.mark.parametrize("day", DAYS)
def test_bar_flows_equal_exchange_running_total_change(
    day: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    if not (BRONZE / day / "NEO").is_dir():
        pytest.skip(f"bronze {day} not available")
    sums: dict[tuple[int, str, str], float] = defaultdict(float)
    resets: list[str] = []
    real_row = engine._bar_row_dict

    def capture(row: Any, **kwargs: Any) -> Any:
        if "CUM_RESET" in row.quality_flags:
            resets.append(f"{row.symbol} {row.bar_sec}s {row.bar_end.isoformat()}")
        for name, column in COLUMNS.items():
            value = getattr(row, column)
            if value is not None:
                assert value >= 0, (row.symbol, column, row.bar_end)
                sums[(row.bar_sec, row.symbol, name)] += value
        return real_row(row, **kwargs)

    monkeypatch.setattr(engine, "_bar_row_dict", capture)
    with pytest.raises(SystemExit) as done:
        engine.main(["--date", day, "--mode", "REPLAY", "--modules", "bars", "--dry-run",
                     "--bronze-root", str(BRONZE)])
    assert done.value.code == 0

    raw = RawTotals()
    _stream(day, raw.take)
    keys = sorted(raw.start)
    mismatches = []
    for symbol, name in keys:
        expected = raw.change((symbol, name))
        for sec in SECONDS:
            got = sums[(sec, symbol, name)]
            tolerance = 1.0 if name == "val" else 0.0  # VND float sum
            if abs(got - expected) > tolerance:
                mismatches.append((symbol, name, sec, got, expected))
    symbols = {s for s, _ in keys}
    front = {
        sec: sums[(sec, FRONT, "f_buy")] - sums[(sec, FRONT, "f_sell")] for sec in SECONDS
    }
    summary = {
        "day": day, "symbols": len(symbols), "identities": len(keys) * len(SECONDS),
        "mismatches": len(mismatches), "cum_reset_bars": len(resets),
        "front_net_contracts": front,
        "front_raw_change": raw.change((FRONT, "f_buy")) - raw.change((FRONT, "f_sell")),
    }
    print("ACCEPT " + json.dumps(summary))
    if os.environ.get("UC_ACCEPT_OUT"):
        with open(os.environ["UC_ACCEPT_OUT"], "a", encoding="utf-8") as fh:
            fh.write(json.dumps(summary) + "\n")
    assert not mismatches, mismatches[:10]
    assert not resets, resets[:10]
    if day == "2026-11-18":
        assert front == {15: -3142.0, 60: -3142.0}
