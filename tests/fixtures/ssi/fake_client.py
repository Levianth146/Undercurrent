"""Fake SSI client — never opens a network socket (ssi-sdk 3 snake_case rows)."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from undercurrent.providers.ssi.auth import AuthError, AuthResult


def _camel_token(access: str) -> dict[str, Any]:
    """ssi-sdk 3 Token.to_dict() shape."""
    return {
        "accessToken": access,
        "tokenType": "Bearer",
        "expiresAt": 9999999999,
        "refreshToken": "refresh",
        "refreshExpiresAt": 9999999999,
    }


def _bars(
    symbol: str, start: date, end: date, *, close: float = 100.0, empty: bool = False
) -> list[dict[str, Any]]:
    if empty:
        return []
    rows: list[dict[str, Any]] = []
    cur = start
    px = close
    while cur <= end:
        if cur.weekday() < 5:
            rows.append(
                {
                    "symbol": symbol,
                    "trading_date": cur.strftime("%Y/%m/%d"),
                    "open_price": px,
                    "high_price": px + 1,
                    "low_price": px - 1,
                    "close_price": px,
                    "average_price": px,
                    "total_match": 1000,
                    "total_match_value": px * 1000,
                    "total_deal": 0,
                    "total_deal_value": 0,
                    "total_foreign_buy": 0,
                    "total_foreign_buy_value": 0,
                    "total_foreign_sell": 0,
                    "total_foreign_sell_value": 0,
                    "remain_foreign_room": None,
                    "total_foreign_room": None,
                    "ceiling": None,
                    "floor": None,
                    "ref_price": None,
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
        empty_symbols: set[str] | None = None,
    ) -> None:
        self.constituents = constituents or ["AAA", "BBB", "CCC"]
        self.fail_symbols = fail_symbols or set()
        self.auth_error_on = auth_error_on or set()
        self.empty_symbols = empty_symbols or set()
        self.calls: list[tuple[str, str, date, date]] = []

    async def get_securities_info_by_index(self, index: str = "VN30") -> dict[str, Any]:
        return {"data": [{"symbol": s} for s in self.constituents]}

    async def securities_info_by_index(self, index: str = "VN30") -> dict[str, Any]:
        return await self.get_securities_info_by_index(index)

    async def get_securities_summary_historical(
        self, symbol: str, from_d: date, to_d: date
    ) -> dict[str, Any]:
        self.calls.append(("equity", symbol, from_d, to_d))
        if symbol in self.auth_error_on:
            raise AuthError("AUTH")
        if symbol in self.fail_symbols:
            raise RuntimeError(f"fail:{symbol}")
        return {
            "data": _bars(
                symbol, from_d, to_d, empty=symbol in self.empty_symbols
            )
        }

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
        self.refresh_calls = 0
        self.otp_calls = 0

    def try_cached(self) -> AuthResult | None:
        if not self.cached:
            return None
        return AuthResult(ok=True, token_dict=dict(self.cached))

    def refresh(self) -> AuthResult:
        self.refresh_calls += 1
        if not self.refresh_ok:
            raise RuntimeError("refresh failed")
        return AuthResult(ok=True, token_dict=_camel_token("refreshed-token"))

    def request_otp(self, *, timeout_s: float) -> AuthResult:
        self.otp_calls += 1
        _ = timeout_s
        if not self.otp_ok:
            raise AuthError("AUTH")
        return AuthResult(ok=True, token_dict=_camel_token("otp-token"))
