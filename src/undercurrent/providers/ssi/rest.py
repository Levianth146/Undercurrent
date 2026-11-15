"""Thin SSI REST wrapper: 1 rps, retries, ssi-sdk 3 SdkTransport."""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import date, timedelta
from typing import Any, Protocol

from undercurrent.collector.rate_limiter import AsyncTokenBucket
from undercurrent.providers.ssi.auth import AuthError, SsiAuth, map_sdk_auth_error
from undercurrent.providers.ssi.normalize import normalize_market_payload, to_plain

log = logging.getLogger(__name__)


class SsiTransport(Protocol):
    async def securities_summary_historical(
        self, symbol: str, from_d: date, to_d: date
    ) -> dict[str, Any]: ...

    async def index_summary_historical(
        self, index: str, from_d: date, to_d: date
    ) -> dict[str, Any]: ...

    async def securities_info_by_index(self, index: str) -> dict[str, Any]: ...


def _fmt_ssi_date(d: date) -> str:
    return d.strftime("%Y/%m/%d")


def _sdk_call(fn: Any, *args: Any, **kwargs: Any) -> Any:
    try:
        return fn(*args, **kwargs)
    except Exception as exc:
        mapped = map_sdk_auth_error(exc)
        if mapped:
            raise mapped from exc
        raise


class SdkTransport:
    """Live ssi-sdk 3 transport (methods from scripts/ssi_sdk_introspect.py)."""

    def __init__(self, ssi_auth: SsiAuth) -> None:
        try:
            from ssi_sdk import Data
        except ImportError as exc:
            raise AuthError("USAGE") from exc
        self._auth = ssi_auth.sdk_auth
        self._data = Data(self._auth)

    def _market_data(self) -> Any:
        return self._data.market_data

    async def securities_summary_historical(
        self, symbol: str, from_d: date, to_d: date
    ) -> dict[str, Any]:
        md = self._market_data()

        def _call() -> Any:
            return _sdk_call(
                md.get_securities_summary_historical,
                symbol,
                _fmt_ssi_date(from_d),
                _fmt_ssi_date(to_d),
            )

        raw = await asyncio.to_thread(_call)
        return normalize_market_payload(raw)

    async def index_summary_historical(
        self, index: str, from_d: date, to_d: date, *, day_retries: int = 3
    ) -> dict[str, Any]:
        """ssi-sdk exposes only single-day get_index_summary_historical(index, trading_date).

        Expand [from_d, to_d] to weekday calls at ≤1 rps. Transient failures retry
        **per day** (never re-fetch already completed days).
        """
        md = self._market_data()

        def _one_day(trading_date: str) -> Any:
            delay = 0.25
            last_exc: Exception | None = None
            for attempt in range(day_retries + 1):
                try:
                    return _sdk_call(
                        md.get_index_summary_historical, index, trading_date
                    )
                except AuthError:
                    raise
                except Exception as exc:
                    last_exc = exc
                    if attempt >= day_retries:
                        break
                    time.sleep(delay)
                    delay *= 2
                    log.info(
                        "ssi_index_day_retry",
                        extra={"index": index, "day": trading_date, "attempt": attempt},
                    )
            assert last_exc is not None
            raise last_exc

        def _call() -> list[dict[str, Any]]:
            rows: list[dict[str, Any]] = []
            cur = from_d
            first = True
            while cur <= to_d:
                if cur.weekday() < 5:
                    if not first:
                        time.sleep(1.0)
                    first = False
                    res = _one_day(_fmt_ssi_date(cur))
                    if res is None:
                        cur += timedelta(days=1)
                        continue
                    plain = to_plain(res)
                    if isinstance(plain, dict):
                        plain.setdefault("symbol", index)
                        rows.append(plain)
                cur += timedelta(days=1)
            return rows

        raw = await asyncio.to_thread(_call)
        return normalize_market_payload(raw)

    async def securities_info_by_index(self, index: str) -> dict[str, Any]:
        md = self._market_data()

        def _call() -> Any:
            return _sdk_call(md.get_securities_info_by_index, index)

        raw = await asyncio.to_thread(_call)
        return normalize_market_payload(raw)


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
        # Outer window retries disabled — SdkTransport retries per day.
        return await self._call(
            "get_index_summary_historical",
            lambda: self._transport.index_summary_historical(index, from_d, to_d),
            max_retries=0,
        )

    async def get_securities_info_by_index(self, index: str = "VN30") -> dict[str, Any]:
        return await self._call(
            "get_securities_info_by_index",
            lambda: self._transport.securities_info_by_index(index),
        )

    async def _call(
        self, name: str, fn: Any, *, max_retries: int | None = None
    ) -> dict[str, Any]:
        retries = self.max_retries if max_retries is None else max_retries
        delay = 0.25
        attempt = 0
        last_exc: Exception | None = None
        while True:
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
                    continue  # reauth does not consume a transient retry
                raise
            except NotImplementedError:
                raise
            except Exception as exc:
                mapped = map_sdk_auth_error(exc)
                if mapped is not None:
                    if self._auth is not None and not self._reauth_used:
                        self._reauth_used = True
                        self._auth.ensure_session()
                        continue
                    raise mapped from exc
                last_exc = exc
                if attempt >= retries:
                    break
                await asyncio.sleep(delay)
                delay *= 2
                log.info("ssi_retry", extra={"call": name, "attempt": attempt})
                attempt += 1
        assert last_exc is not None
        raise last_exc
