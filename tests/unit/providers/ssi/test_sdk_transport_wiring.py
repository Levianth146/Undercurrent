"""Offline wiring checks for SdkTransport against introspected ssi-sdk 3 signatures."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from undercurrent.providers.ssi.auth import AuthError
from undercurrent.providers.ssi.rest import SdkTransport


class _FakeMd:
    def __init__(self) -> None:
        self.equity_calls: list[tuple[str, str, str]] = []
        self.index_calls: list[tuple[str, str]] = []
        self.info_calls: list[str] = []

    def get_securities_summary_historical(
        self, symbol: str, from_date: str, to_date: str
    ) -> list[dict[str, Any]]:
        self.equity_calls.append((symbol, from_date, to_date))
        return [
            {
                "symbol": symbol,
                "trading_date": from_date,
                "close_price": 100.0,
                "total_match": 1,
            }
        ]

    def get_index_summary_historical(
        self, index: str, trading_date: str
    ) -> dict[str, Any] | None:
        self.index_calls.append((index, trading_date))
        if trading_date.endswith("/02"):
            return {
                "trading_date": trading_date,
                "index_value": 1200.0,
                "total_match": 10,
            }
        return None

    def get_securities_info_by_index(self, index: str) -> list[dict[str, Any]]:
        self.info_calls.append(index)
        return [{"symbol": "AAA", "index": index}, {"symbol": "BBB", "index": index}]


@pytest.fixture
def transport() -> tuple[SdkTransport, _FakeMd]:
    fake_md = _FakeMd()

    class _Data:
        market_data = fake_md

    tr = object.__new__(SdkTransport)
    tr._auth = object()  # type: ignore[attr-defined]
    tr._data = _Data()  # type: ignore[attr-defined]
    return tr, fake_md


@pytest.mark.asyncio
async def test_securities_summary_historical_wired(
    transport: tuple[SdkTransport, _FakeMd],
) -> None:
    tr, md = transport
    out = await tr.securities_summary_historical(
        "AAA", date(2026, 1, 1), date(2026, 1, 5)
    )
    assert out["data"][0]["symbol"] == "AAA"
    assert md.equity_calls == [("AAA", "2026/01/01", "2026/01/05")]


@pytest.mark.asyncio
async def test_index_summary_historical_expands_weekdays(
    transport: tuple[SdkTransport, _FakeMd], monkeypatch: pytest.MonkeyPatch
) -> None:
    tr, md = transport
    monkeypatch.setattr("undercurrent.providers.ssi.rest.time.sleep", lambda _s: None)
    out = await tr.index_summary_historical("VNINDEX", date(2026, 1, 1), date(2026, 1, 5))
    # 2026-01-01 Thu … 01-05 Mon → weekdays 1,2,5
    assert len(md.index_calls) == 3
    assert all(c[0] == "VNINDEX" for c in md.index_calls)
    assert out["data"][0]["symbol"] == "VNINDEX"
    assert out["data"][0]["index_value"] == 1200.0


@pytest.mark.asyncio
async def test_securities_info_by_index_wired(
    transport: tuple[SdkTransport, _FakeMd],
) -> None:
    tr, md = transport
    out = await tr.securities_info_by_index("VN30")
    assert md.info_calls == ["VN30"]
    assert {r["symbol"] for r in out["data"]} == {"AAA", "BBB"}


@pytest.mark.asyncio
async def test_index_auth_error_mapped(
    transport: tuple[SdkTransport, _FakeMd], monkeypatch: pytest.MonkeyPatch
) -> None:
    tr, md = transport
    monkeypatch.setattr("undercurrent.providers.ssi.rest.time.sleep", lambda _s: None)

    def boom(index: str, trading_date: str) -> None:
        raise RuntimeError("[401] token expired")

    md.get_index_summary_historical = boom  # type: ignore[method-assign]
    with pytest.raises(AuthError):
        await tr.index_summary_historical("VN30", date(2026, 1, 2), date(2026, 1, 2))
