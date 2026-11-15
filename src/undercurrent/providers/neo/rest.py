"""NEO market-data REST client — allowlisted paths only."""

from __future__ import annotations

import re
from typing import Any

import httpx

from undercurrent.collector.dq_sink import DqIssue, DqSink
from undercurrent.collector.rate_limiter import AsyncTokenBucket
from undercurrent.common.clock import now_hcm, session_date_of

# Forbidden trading/order/account path fragments (also guarded by test_no_trading).
FORBIDDEN = re.compile(
    r"/(orders?|trading|asset|account|portfolio|place|cancel|modify)\b",
    re.IGNORECASE,
)

ALLOWED_PREFIXES = (
    "/stock/stockDetailByIndex",
    "/stock/stockDetail",
    "/stock/fuStockDetail",
    "/stock/stockList",
    "/market/marketStatus",
    "/market/intradayMarketIndex",
    "/market/marketIndexDetail",
    "/market/indexList",
)


class NeoRestClient:
    def __init__(
        self,
        *,
        base_url: str,
        token: str,
        device_id: str,
        limiter: AsyncTokenBucket,
        dq: DqSink | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.device_id = device_id
        self.limiter = limiter
        self.dq = dq
        self._client = client or httpx.AsyncClient(timeout=30.0)
        self._owns_client = client is None

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.token}",
            "x-device": self.device_id,
            "x-devicetype": "Chrome",
        }

    def _check_path(self, path: str) -> None:
        if FORBIDDEN.search(path):
            raise PermissionError(f"refusing non-market endpoint {path}")
        if not any(path.startswith(p) for p in ALLOWED_PREFIXES):
            raise PermissionError(f"path not allowlisted: {path}")

    async def get_json(self, path: str, params: dict[str, Any] | None = None) -> Any:
        self._check_path(path)
        await self.limiter.acquire()
        r = await self._client.get(
            f"{self.base_url}{path}", params=params or {}, headers=self._headers()
        )
        if r.status_code == 429:
            if self.dq:
                ts = now_hcm()
                self.dq.emit(
                    DqIssue(
                        code="RATE_LIMITED",
                        ts=ts,
                        session_date=session_date_of(ts),
                        severity="warn",
                        detail={"path": path},
                    )
                )
            raise RuntimeError("RATE_LIMITED")
        r.raise_for_status()
        return r.json()

    async def stock_detail_by_index(self, index_code: str = "VN30") -> Any:
        return await self.get_json(
            "/stock/stockDetailByIndex",
            {"indexCode": index_code, "pageSize": 1000},
        )

    async def stock_detail(self, symbols: list[str], stock_type: str = "ST") -> Any:
        return await self.get_json(
            "/stock/stockDetail",
            {"symbols": ",".join(symbols), "stockType": stock_type, "pageSize": 1000},
        )

    async def fu_stock_detail(self, stock_type: str = "FUVN30") -> Any:
        return await self.get_json(
            "/stock/fuStockDetail",
            {"stockType": stock_type, "pageSize": 1000},
        )

    async def market_status(self, market_code: str = "ALL") -> Any:
        return await self.get_json("/market/marketStatus", {"marketCode": market_code})

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()
