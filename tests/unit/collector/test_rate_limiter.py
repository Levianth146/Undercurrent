"""Async token bucket — default 4 rps, never above 5."""

from __future__ import annotations

import time

import pytest

from undercurrent.collector.rate_limiter import AsyncTokenBucket


@pytest.mark.asyncio
async def test_acquire_respects_rate() -> None:
    bucket = AsyncTokenBucket(rate=4.0, capacity=1.0)
    await bucket.acquire()
    t0 = time.monotonic()
    await bucket.acquire()
    elapsed = time.monotonic() - t0
    assert elapsed >= 0.2  # ~1/4 s


def test_rate_capped_at_five() -> None:
    b = AsyncTokenBucket(rate=10.0)
    assert b.rate == 5.0
