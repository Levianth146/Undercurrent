"""Thin SSI REST wrapper: 1 rps, retries, injectable transport for tests."""

from __future__ import annotations

import asyncio
import logging
from datetime import date
from typing import Any, Protocol

from undercurrent.collector.rate_limiter import AsyncTokenBucket
from undercurrent.providers.ssi.auth import AuthError, SsiAuth, SsiSession

log = logging.getLogger(__name__)


class SsiTransport(Protocol):
    async def securities_summary_historical(
        self, symbol: str, from_d: date, to_d: date
    ) -> dict[str, Any]: ...

    async def index_summary_historical(
        self, index: str, from_d: date, to_d: date
    ) -> dict[str, Any]: ...

    async def securities_info_by_index(self, index: str) -> dict[str, Any]: ...


class SdkTransport:
    def __init__(self, session: SsiSession) -> None:
        self._session = session
        # Real SDK binding deferred — methods raise if called without install.
        try:
            import ssi_sdk  # noqa: F401
        except ImportError as exc:
            raise AuthError("USAGE") from exc

    async def securities_summary_historical(
        self, symbol: str, from_d: date, to_d: date
    ) -> dict[str, Any]:
        raise NotImplementedError("live SDK call — use laptop with [ssi] extra")

    async def index_summary_historical(
        self, index: str, from_d: date, to_d: date
    ) -> dict[str, Any]:
        raise NotImplementedError("live SDK call — use laptop with [ssi] extra")

    async def securities_info_by_index(self, index: str) -> dict[str, Any]:
        raise NotImplementedError("live SDK call — use laptop with [ssi] extra")


class SsiRestClient:
    def __init__(
        self,
        *,
        transport: SsiTransport,
        auth: SsiAuth | None = None,
        rate: float = 1.0,
        max_retries: int = 3,
    ) -> None:
        if rate > 1.0:
            rate = 1.0
        self._transport = transport
        self._auth = auth
        self._bucket = AsyncTokenBucket(rate=rate)
        self.max_retries = max_retries
        self._reauth_used = False

    async def get_securities_summary_historical(
        self, symbol: str, from_d: date, to_d: date
    ) -> dict[str, Any]:
        return await self._call(
            "get_securities_summary_historical",
            lambda: self._transport.securities_summary_historical(symbol, from_d, to_d),
        )

    async def get_index_summary_historical(
        self, index: str, from_d: date, to_d: date
    ) -> dict[str, Any]:
        return await self._call(
            "get_index_summary_historical",
            lambda: self._transport.index_summary_historical(index, from_d, to_d),
        )

    async def get_securities_info_by_index(self, index: str = "VN30") -> dict[str, Any]:
        return await self._call(
            "get_securities_info_by_index",
            lambda: self._transport.securities_info_by_index(index),
        )

    async def _call(self, name: str, fn: Any) -> dict[str, Any]:
        delay = 0.25
        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            await self._bucket.acquire()
            try:
                result = await fn()
                if not isinstance(result, dict):
                    raise TypeError(f"{name} expected dict")
                return result
            except AuthError:
                if self._auth is not None and not self._reauth_used:
                    self._reauth_used = True
                    self._auth.ensure_session()
                    continue
                raise
            except Exception as exc:
                last_exc = exc
                if attempt >= self.max_retries:
                    break
                await asyncio.sleep(delay)
                delay *= 2
                log.info("ssi_retry", extra={"call": name, "attempt": attempt})
        assert last_exc is not None
        raise last_exc
