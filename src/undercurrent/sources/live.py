"""LiveSource — same-host bronze hourly *.jsonl.zst tailer (no NEO WS)."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from pathlib import Path

import zstandard as zstd

from undercurrent.store.bronze_reader import BronzeRecord, _parse_line


def _read_lines(path: Path) -> list[bytes]:
    """Read all non-empty lines from a jsonl or jsonl.zst file."""
    if path.suffix == ".zst" or path.name.endswith(".jsonl.zst"):
        dctx = zstd.ZstdDecompressor()
        with path.open("rb") as f:
            with dctx.stream_reader(f) as reader:
                data = reader.read()
        return [ln for ln in data.splitlines() if ln.strip()]
    with path.open("rb") as f:
        return [ln for ln in f.read().splitlines() if ln.strip()]


class LiveSource:
    """Tail collector bronze files; roll to the next hour when created.

    Each poll gathers newly visible lines across hour files and emits them in
    ``(recv_ts, seq)`` order so Live matches ReplaySource on the same bytes.
    """

    def __init__(
        self,
        *,
        bronze_root: Path,
        session_date: str,
        provider: str = "NEO",
        poll_sec: float = 1.0,
    ) -> None:
        self._root = bronze_root
        self._session_date = session_date
        self._provider = provider.upper()
        self._poll_sec = poll_sec

    def _day_dir(self) -> Path:
        day = self._root / self._session_date / self._provider
        if day.is_dir():
            return day
        alt = self._root / self._provider
        return alt if alt.is_dir() else day

    def _hour_files(self) -> list[Path]:
        d = self._day_dir()
        if not d.is_dir():
            return []
        return sorted(p for p in d.iterdir() if p.is_file() and (".jsonl" in p.name))

    async def events(self) -> AsyncIterator[BronzeRecord]:
        """Yield newly appended frames; stops when caller cancels."""
        seen_lines: dict[Path, int] = {}
        while True:
            batch: list[BronzeRecord] = []
            for path in self._hour_files():
                try:
                    lines = _read_lines(path)
                except OSError:
                    continue
                start = seen_lines.get(path, 0)
                if len(lines) <= start:
                    continue
                for line in lines[start:]:
                    rec = _parse_line(path, line, self._provider)
                    if rec is not None:
                        batch.append(rec)
                seen_lines[path] = len(lines)
            if batch:
                batch.sort(key=lambda r: (r.recv_ts, r.seq))
                for rec in batch:
                    yield rec
            else:
                await asyncio.sleep(self._poll_sec)
