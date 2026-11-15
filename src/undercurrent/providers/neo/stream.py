"""NEO market WebSocket — wss only, handshake-header auth, batched subscribe."""

from __future__ import annotations

import asyncio
import json
import random
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass

import websockets
from websockets.asyncio.client import ClientConnection

BACKOFF = [1, 2, 5, 10, 30]


@dataclass(frozen=True)
class WsFrame:
    kind: str  # "binary" | "text"
    data: bytes | str


def batch_symbols(symbols: Sequence[str], batch_size: int) -> list[list[str]]:
    if batch_size < 1:
        raise ValueError("batch_size must be >= 1")
    return [list(symbols[i : i + batch_size]) for i in range(0, len(symbols), batch_size)]


def subscribe_message(channel: str, list_id: Sequence[str]) -> str:
    return json.dumps({"type": "sub", "channel": channel, "listId": list(list_id)})


def unsubscribe_message(channel: str, list_id: Sequence[str]) -> str:
    return json.dumps({"type": "unsub", "channel": channel, "listId": list(list_id)})


class NeoStreamClient:
    def __init__(
        self,
        *,
        host: str,
        path: str = "/stock-stream/broker",
        device_id: str,
        origin: str = "https://neoinvest.vpbanks.com.vn",
        batch_size: int = 10,
    ) -> None:
        self.host = host
        self.path = path
        self.device_id = device_id
        self.origin = origin
        self.batch_size = batch_size
        self._ws: ClientConnection | None = None
        self.conn_id: str = ""
        self._subs: list[tuple[str, list[str]]] = []
        self.next_handshake_token: str | None = None

    @property
    def url(self) -> str:
        return f"wss://{self.host}{self.path}"

    def handshake_headers(self, token: str) -> list[tuple[str, str]]:
        return [
            ("Authorization", f"Bearer {token}"),
            ("x-device", self.device_id),
            ("x-devicetype", "Chrome"),
            ("Origin", self.origin),
        ]

    async def connect(self, token: str, conn_id: str) -> None:
        await self.close()
        self._subs.clear()
        self.conn_id = conn_id
        self.next_handshake_token = token
        self._ws = await websockets.connect(
            self.url,
            additional_headers=self.handshake_headers(token),
            open_timeout=15,
            ping_interval=20,
        )

    async def subscribe(self, channel: str, list_id: Sequence[str]) -> None:
        if self._ws is None:
            raise RuntimeError("not connected")
        if channel != "stockInfo" and len(list_id) <= self.batch_size:
            batches = [list(list_id)]
        else:
            batches = batch_symbols(list_id, self.batch_size) if list_id else [[]]
        for batch in batches:
            msg = subscribe_message(channel, batch)
            await self._ws.send(msg)
            self._subs.append((channel, batch))

    async def unsubscribe(self, channel: str, list_id: Sequence[str]) -> None:
        if self._ws is None or not list_id:
            return
        await self._ws.send(unsubscribe_message(channel, list_id))

    async def frames(self) -> AsyncIterator[WsFrame]:
        if self._ws is None:
            raise RuntimeError("not connected")
        async for message in self._ws:
            if isinstance(message, bytes):
                yield WsFrame("binary", message)
            else:
                yield WsFrame("text", str(message))

    async def close(self) -> None:
        if self._ws is not None:
            await self._ws.close()
            self._ws = None

    async def sleep_backoff(self, attempt: int) -> None:
        """Backoff only — connect/subscribe happen at the top of the collector loop."""
        base = BACKOFF[min(attempt, len(BACKOFF) - 1)]
        delay = base * (0.5 + random.random())
        await asyncio.sleep(delay)


def build_stock_info_batches(
    equities: Sequence[str], futures: Sequence[str], batch_size: int
) -> list[list[str]]:
    return batch_symbols(list(equities) + list(futures), batch_size)
