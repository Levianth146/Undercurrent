from __future__ import annotations

import time
from datetime import date

import pytest
from tests.fixtures.ssi.fake_client import FakeSsiClient

from undercurrent.providers.ssi.rest import SsiRestClient


@pytest.mark.asyncio
async def test_rate_limit_one_rps() -> None:
    fake = FakeSsiClient()
    client = SsiRestClient(transport=fake, rate=1.0, max_retries=0)
    t0 = time.monotonic()
    await client.get_securities_summary_historical("AAA", date(2026, 1, 1), date(2026, 1, 2))
    await client.get_securities_summary_historical("AAA", date(2026, 1, 3), date(2026, 1, 4))
    elapsed = time.monotonic() - t0
    assert elapsed >= 0.9


@pytest.mark.asyncio
async def test_retries_then_ok() -> None:
    class Flaky:
        def __init__(self) -> None:
            self.n = 0
            self.inner = FakeSsiClient()

        async def securities_summary_historical(self, symbol, from_d, to_d):
            self.n += 1
            if self.n < 3:
                raise RuntimeError("transient")
            return await self.inner.securities_summary_historical(symbol, from_d, to_d)

        async def index_summary_historical(self, index, from_d, to_d):
            return await self.inner.index_summary_historical(index, from_d, to_d)

        async def securities_info_by_index(self, index: str = "VN30"):
            return await self.inner.get_securities_info_by_index(index)

    client = SsiRestClient(transport=Flaky(), rate=100.0, max_retries=3)
    # rate capped to 1.0 internally
    data = await client.get_securities_summary_historical(
        "AAA", date(2026, 1, 1), date(2026, 1, 5)
    )
    assert "data" in data
