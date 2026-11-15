"""Append-only zstd JSONL bronze writer.

Each line is a self-contained zstd frame so files remain readable after crash
and support true append without an open streaming session.
"""

from __future__ import annotations

import json
from pathlib import Path

import zstandard as zstd

from undercurrent.collector.bronze_models import BronzeFrameRecord
from undercurrent.common.clock import HCM


class BronzeWriter:
    def __init__(self, bronze_dir: str | Path) -> None:
        self.root = Path(bronze_dir)
        self._seq_by_conn: dict[str, int] = {}
        self._cctx = zstd.ZstdCompressor(level=3)

    def next_seq(self, conn_id: str) -> int:
        n = self._seq_by_conn.get(conn_id, 0)
        self._seq_by_conn[conn_id] = n + 1
        return n

    def _path_for(self, record: BronzeFrameRecord) -> Path:
        hour = record.recv_ts.astimezone(HCM).strftime("%H")
        day = record.session_date.isoformat()
        return self.root / day / record.provider / f"{record.topic}-{hour}.jsonl.zst"

    def flush(self) -> None:
        """Close is a no-op for per-line appends; provided for FR-012 flush semantics."""
        return

    def write(self, record: BronzeFrameRecord) -> Path:
        path = self._path_for(record)
        path.parent.mkdir(parents=True, exist_ok=True)
        line = (json.dumps(record.to_dict(), ensure_ascii=False) + "\n").encode("utf-8")
        with path.open("ab") as fh:
            fh.write(self._cctx.compress(line))
        return path

    def close(self) -> None:
        return


def read_bronze_file(path: Path) -> list[dict[str, object]]:
    """Decompress concatenated zstd frames and parse JSONL."""
    dctx = zstd.ZstdDecompressor()
    with path.open("rb") as fh, dctx.stream_reader(fh) as reader:
        data = reader.read()
    rows: list[dict[str, object]] = []
    for line in data.decode("utf-8").splitlines():
        if not line:
            continue
        parsed: object = json.loads(line)
        if isinstance(parsed, dict):
            rows.append(parsed)
    return rows
