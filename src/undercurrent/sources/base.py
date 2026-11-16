"""Source protocol — ordered market event stream for the engine."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Protocol

from undercurrent.store.bronze_reader import BronzeRecord


class Source(Protocol):
    """Async iterator of bronze records in engine event order."""

    def events(self) -> AsyncIterator[BronzeRecord]: ...
