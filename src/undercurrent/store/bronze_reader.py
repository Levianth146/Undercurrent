"""Read bronze JSONL[.zst] and yield records sorted by (recv_ts, seq)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import zstandard as zstd


@dataclass(frozen=True)
class BronzeRecord:
    path: Path
    recv_ts: datetime
    seq: int
    topic: str
    provider: str
    payload: Any
    raw_line: bytes
    encoding: str | None = None
    key: str | None = None


def _open_lines(path: Path) -> Iterator[bytes]:
    if path.suffix == ".zst" or path.name.endswith(".jsonl.zst"):
        dctx = zstd.ZstdDecompressor()
        with path.open("rb") as f:
            with dctx.stream_reader(f) as reader:
                buf = b""
                while True:
                    chunk = reader.read(65536)
                    if not chunk:
                        break
                    buf += chunk
                    while b"\n" in buf:
                        line, buf = buf.split(b"\n", 1)
                        if line.strip():
                            yield line
                if buf.strip():
                    yield buf
    else:
        with path.open("rb") as f:
            for line in f:
                if line.strip():
                    yield line


def iter_bronze_files(
    bronze_root: Path, session_date: str, provider: str | None = None
) -> list[Path]:
    day = bronze_root / session_date
    if not day.is_dir():
        # fixture layout: bronze_root/NEO/...
        day = bronze_root
    paths: list[Path] = []
    for prov_dir in sorted(day.iterdir()) if day.is_dir() else []:
        if not prov_dir.is_dir():
            continue
        if provider and provider != "all" and prov_dir.name.upper() != provider.upper():
            continue
        if prov_dir.name.upper() not in {"NEO", "SSI"}:
            continue
        for p in sorted(prov_dir.glob("*")):
            if p.is_file() and (".jsonl" in p.name):
                paths.append(p)
    return paths


def load_bronze_sorted(
    bronze_root: Path,
    session_date: str,
    *,
    provider: str = "all",
) -> list[BronzeRecord]:
    records: list[BronzeRecord] = []
    for path in iter_bronze_files(bronze_root, session_date, provider):
        prov = path.parent.name.upper()
        for line in _open_lines(path):
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(obj, dict):
                continue
            topic = str(obj.get("topic") or "")
            # Skip _conn — may hold legacy non-dict payload_json
            if topic.startswith("_conn") or topic == "_conn":
                continue
            recv_raw = obj.get("recv_ts")
            if not recv_raw:
                continue
            recv_ts = datetime.fromisoformat(str(recv_raw).replace("Z", "+00:00"))
            seq = int(obj.get("seq") or 0)
            encoding = obj.get("encoding")
            payload: Any
            if encoding == "b64" or obj.get("payload_b64"):
                import base64

                payload = base64.b64decode(obj["payload_b64"])
            elif "payload_json" in obj:
                payload = obj["payload_json"]
                if not isinstance(payload, dict):
                    continue
            else:
                payload = obj.get("payload")
            records.append(
                BronzeRecord(
                    path=path,
                    recv_ts=recv_ts,
                    seq=seq,
                    topic=topic,
                    provider=str(obj.get("provider") or prov),
                    payload=payload,
                    raw_line=line,
                    encoding=str(encoding) if encoding else None,
                    key=str(obj["key"]) if obj.get("key") else None,
                )
            )
    records.sort(key=lambda r: (r.recv_ts, r.seq))
    return records
