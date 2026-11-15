"""Fake SSI client — never opens a network socket."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any


def _bars(symbol: str, start: date, end: date, *, close: float = 100.0) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    cur = start
    px = close
    while cur <= end:
        if cur.weekday() < 5:
            rows.append(
                {
                    "Symbol": symbol,
                    "TradingDate": cur.strftime("%Y/%m/%d"),
                    "OpenPrice": px,
                    "HighestPrice": px + 1,
                    "LowestPrice": px - 1,
                    "ClosePrice": px,
                    "ClosePriceAdjusted": px,
                    "TotalMatchVol": 1000,
                    "TotalMatchVal": px * 1000,
                }
            )
            px += 0.1
        cur += timedelta(days=1)
    return rows


class FakeSsiClient:
    def __init__(
        self,
        *,
        constituents: list[str] | None = None,
        fail_symbols: set[str] | None = None,
        auth_error_on: set[str] | None = None,
    ) -> None:
        self.constituents = constituents or ["AAA", "BBB", "CCC"]
        self.fail_symbols = fail_symbols or set()
        self.auth_error_on = auth_error_on or set()
        self.calls: list[tuple[str, str, date, date]] = []

    async def get_securities_info_by_index(self, index: str = "VN30") -> dict[str, Any]:
        return {
            "data": [{"Symbol": s} for s in self.constituents],
        }

    async def securities_info_by_index(self, index: str = "VN30") -> dict[str, Any]:
        return await self.get_securities_info_by_index(index)

    async def get_securities_summary_historical(
        self, symbol: str, from_d: date, to_d: date
    ) -> dict[str, Any]:
        self.calls.append(("equity", symbol, from_d, to_d))
        if symbol in self.auth_error_on:
            from undercurrent.providers.ssi.auth import AuthError

            raise AuthError("AUTH")
        if symbol in self.fail_symbols:
            raise RuntimeError(f"fail:{symbol}")
        return {"data": _bars(symbol, from_d, to_d)}

    async def securities_summary_historical(
        self, symbol: str, from_d: date, to_d: date
    ) -> dict[str, Any]:
        return await self.get_securities_summary_historical(symbol, from_d, to_d)

    async def get_index_summary_historical(
        self, index: str, from_d: date, to_d: date
    ) -> dict[str, Any]:
        self.calls.append(("index", index, from_d, to_d))
        if index in self.fail_symbols:
            raise RuntimeError(f"fail:{index}")
        return {"data": _bars(index, from_d, to_d, close=1000.0)}

    async def index_summary_historical(
        self, index: str, from_d: date, to_d: date
    ) -> dict[str, Any]:
        return await self.get_index_summary_historical(index, from_d, to_d)


class FakeAuthBackend:
    def __init__(
        self,
        *,
        cached: dict[str, Any] | None = None,
        refresh_ok: bool = True,
        otp_ok: bool = True,
    ) -> None:
        self.cached = cached
        self.refresh_ok = refresh_ok
        self.otp_ok = otp_ok

    def try_cached(self) -> dict[str, Any] | None:
        return self.cached

    def refresh(self) -> dict[str, Any]:
        if not self.refresh_ok:
            raise RuntimeError("refresh failed")
        return {"access_token": "refreshed-token"}

    def request_otp(self, *, timeout_s: float) -> dict[str, Any]:
        from undercurrent.providers.ssi.auth import AuthError

        if not self.otp_ok:
            raise AuthError("AUTH")
        return {"access_token": "otp-token"}
