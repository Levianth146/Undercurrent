"""Fake SSI client with one cash-dividend ex-date (no network).

Raw closes rise one 50 VND tick per weekday. After ``rebased`` is set, SSI rewrites
``close_price`` before the ex-date by one constant factor and leaves
``price_change_percent``, volume and value unchanged — as seen on FPT 2026-11-27.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from tests.fixtures.ssi.fake_client import FakeSsiClient

FIRST = date(2026, 1, 5)
EX_DATE = date(2026, 3, 11)
DIVIDEND = 1_000


def _weekdays(start: date, end: date) -> list[date]:
    out, cur = [], start
    while cur <= end:
        if cur.weekday() < 5:
            out.append(cur)
        cur += timedelta(days=1)
    return out


def _raw_series(step: int = 50) -> dict[date, tuple[int, int]]:
    """day → (raw close, reference price); the close is ``step`` VND above it."""
    out: dict[date, tuple[int, int]] = {}
    prev = 50_000
    for d in _weekdays(FIRST, date(2026, 3, 31)):
        ref = prev - DIVIDEND if d == EX_DATE else prev
        close = ref + step
        out[d] = (close, ref)
        prev = close
    return out


RAW = _raw_series()
_PRE_EX = max(d for d in RAW if d < EX_DATE)
FACTOR = (RAW[_PRE_EX][0] - DIVIDEND) / RAW[_PRE_EX][0]


class RebaseClient(FakeSsiClient):
    def __init__(
        self,
        *,
        rebased: bool = False,
        correct_day: date | None = None,
        reference_noise_day: date | None = None,
        fail_from: date | None = None,
        drop_day: date | None = None,
        unpublished_day: date | None = None,
        step: int = 50,
    ) -> None:
        super().__init__(constituents=["AAA"])
        self.rebased = rebased
        self.correct_day = correct_day
        self.reference_noise_day = reference_noise_day
        self.fail_from = fail_from
        self.drop_day = drop_day
        self.unpublished_day = unpublished_day
        self.raw = _raw_series(step)

    async def get_securities_summary_historical(
        self, symbol: str, from_d: date, to_d: date
    ) -> dict[str, Any]:
        self.calls.append(("equity", symbol, from_d, to_d))
        if self.fail_from is not None and from_d == self.fail_from and (to_d - from_d).days > 8:
            raise RuntimeError("window failed")
        rows = []
        for d in _weekdays(max(from_d, FIRST), to_d):
            if d == self.unpublished_day:
                continue
            if d == self.drop_day and (to_d - from_d).days > 8:
                continue
            close, ref = self.raw[d]
            change = close - ref
            if d == self.reference_noise_day:
                change += 50  # one tick, as on SAB
            px = float(close)
            if self.rebased and d < EX_DATE:
                px = round(close * FACTOR, 3)
            if d == self.correct_day:
                px = close - 500.0
            rows.append(
                {
                    "symbol": symbol,
                    "trading_date": d.strftime("%Y/%m/%d"),
                    "open_price": px,
                    "high_price": px,
                    "low_price": px,
                    "close_price": px,
                    "price_change": change,
                    "price_change_percent": round(change / ref * 100, 2),
                    "total_match": 1000,
                    "total_match_value": close * 1000,
                }
            )
        return {"data": rows}
