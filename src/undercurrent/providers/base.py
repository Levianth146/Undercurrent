"""Provider protocols."""

from __future__ import annotations

from collections.abc import AsyncIterator, Mapping, Sequence
from typing import Any, Protocol


class RestClient(Protocol):
    async def get_json(self, path: str, params: Mapping[str, Any] | None = None) -> Any: ...


class StreamClient(Protocol):
    async def connect(self, token: str) -> None: ...

    async def subscribe(self, channel: str, list_id: Sequence[str]) -> None: ...

    def frames(self) -> AsyncIterator[bytes]: ...

    async def close(self) -> None: ...
