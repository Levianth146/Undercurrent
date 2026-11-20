"""Interactive read p95 < 300ms on fixture day — mark.slow, no waiver."""

from __future__ import annotations

import statistics
import time

import pytest


@pytest.mark.slow
@pytest.mark.asyncio
async def test_read_p95_under_300ms(api_client) -> None:
    paths = [
        "/v1/health",
        "/v1/sessions",
        "/v1/foreign/2026-11-16?at=13:04",
        "/v1/book/2026-11-16?at=10:30",
        "/v1/bars/2026-11-16/VIC",
        "/v1/dq/2026-11-16",
        "/v1/sim/orders",
    ]
    samples: list[float] = []
    for _ in range(5):
        for path in paths:
            t0 = time.perf_counter()
            r = await api_client.get(path)
            dt_ms = (time.perf_counter() - t0) * 1000
            if r.status_code < 500:
                samples.append(dt_ms)
    assert samples, "no successful samples"
    samples.sort()
    idx = min(len(samples) - 1, max(0, int(round(0.95 * (len(samples) - 1)))))
    p95 = samples[idx]
    med = statistics.median(samples)
    print(
        f"read_latency n={len(samples)} med={med:.1f}ms p95={p95:.1f}ms "
        f"min={min(samples):.1f}ms max={max(samples):.1f}ms"
    )
    assert p95 < 300.0, f'p95={p95:.1f}ms n={len(samples)} med={med:.1f}'
