"""N disconnects ⇒ one handshake + one sub set per reconnect; connect clears _subs."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from undercurrent.providers.neo.stream import NeoStreamClient


@pytest.mark.asyncio
async def test_connect_clears_subs() -> None:
    client = NeoStreamClient(host="example.test", device_id="dev", batch_size=10)
    client._subs = [("stockInfo", ["HPG"])]
    fake_ws = MagicMock()
    fake_ws.close = AsyncMock()
    connect = AsyncMock(return_value=fake_ws)
    with patch("undercurrent.providers.neo.stream.websockets.connect", new=connect):
        await client.connect("tok", "c1")
    assert client._subs == []


@pytest.mark.asyncio
@pytest.mark.slow
async def test_n_reconnects_one_handshake_one_sub_set_each() -> None:
    """Simulate loop: connect+subscribe at top only; except only sleeps."""
    handshakes: list[str] = []
    subs_sent: list[tuple[str, list[str]]] = []

    class FakeWS:
        def __init__(self) -> None:
            self.closed = False
            self._n = 0

        async def send(self, msg: str) -> None:
            import json

            data = json.loads(msg)
            if data.get("type") == "sub":
                subs_sent.append((data["channel"], list(data["listId"])))

        async def close(self) -> None:
            self.closed = True

        def __aiter__(self) -> Any:
            return self

        async def __anext__(self) -> bytes:
            self._n += 1
            if self._n == 1:
                raise ConnectionError("drop")
            raise StopAsyncIteration

    connects = 0

    async def fake_connect(*args: Any, **kwargs: Any) -> FakeWS:
        nonlocal connects
        connects += 1
        handshakes.append(kwargs.get("additional_headers", args)[0][0] if False else "ok")
        return FakeWS()

    client = NeoStreamClient(host="example.test", device_id="dev", batch_size=10)
    with patch("undercurrent.providers.neo.stream.websockets.connect", new=fake_connect):
        # emulate collector loop pattern (no connect in except)
        for i in range(3):
            await client.connect(f"tok{i}", f"c{i}")
            await client.subscribe("stockInfo", ["HPG", "VPB"])
            await client.subscribe("marketInfo", ["VN30"])
            assert len(client._subs) == 2
            # consume until drop
            with pytest.raises(ConnectionError):
                async for _ in client.frames():
                    pass
            await client.sleep_backoff(i)

    assert connects == 3
    # each reconnect: stockInfo + marketInfo once (no duplicates from resubscribe_all)
    stock_subs = [s for s in subs_sent if s[0] == "stockInfo"]
    assert len(stock_subs) == 3
    assert all(s[1] == ["HPG", "VPB"] for s in stock_subs)
