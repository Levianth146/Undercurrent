"""Shared async token bucket for NEO REST (default 4 rps, hard cap awareness 5)."""

from __future__ import annotations

import asyncio
import time


class AsyncTokenBucket:
    def __init__(self, rate: float = 4.0, capacity: float | None = None) -> None:
        if rate <= 0:
            raise ValueError("rate must be positive")
        if rate > 5:
            rate = 5.0
        self.rate = rate
        self.capacity = capacity if capacity is not None else max(rate, 1.0)
        self._tokens = self.capacity
        self._updated = time.monotonic()
        self._lock = asyncio.Lock()

    async def acquire(self, tokens: float = 1.0) -> None:
        async with self._lock:
            while True:
                now = time.monotonic()
                elapsed = now - self._updated
                self._updated = now
                self._tokens = min(self.capacity, self._tokens + elapsed * self.rate)
                if self._tokens >= tokens:
                    self._tokens -= tokens
                    return
                need = tokens - self._tokens
                await asyncio.sleep(need / self.rate)
