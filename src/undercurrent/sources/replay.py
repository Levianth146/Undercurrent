"""ReplaySource — wraps F002 streaming bronze merge ordered by (recv_ts, seq)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path

from undercurrent.store.bronze_reader import BronzeRecord, iter_bronze_merged


class ReplaySource:
    """REPLAY Source: finished bronze files via ``iter_bronze_merged``."""

    def __init__(
        self,
        *,
        bronze_root: Path,
        session_date: str,
        provider: str = "NEO",
    ) -> None:
        self._bronze_root = bronze_root
        self._session_date = session_date
        self._provider = provider

    async def events(self) -> AsyncIterator[BronzeRecord]:
        for rec in iter_bronze_merged(
            self._bronze_root, self._session_date, provider=self._provider
        ):
            yield rec
