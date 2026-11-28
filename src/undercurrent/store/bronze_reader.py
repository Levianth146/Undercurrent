"""Read bronze JSONL[.zst] via streaming k-way merge on (recv_ts, seq)."""

from __future__ import annotations

import base64
import heapq
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import orjson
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
    conn_id: str | None = None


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


def _parse_line(path: Path, line: bytes, provider: str) -> BronzeRecord | None:
    try:
        obj = orjson.loads(line)
    except orjson.JSONDecodeError:
        return None
    if not isinstance(obj, dict):
        return None
    topic = str(obj.get("topic") or "")
    if topic.startswith("_conn") or topic == "_conn":
        return None
    recv_raw = obj.get("recv_ts")
    if not recv_raw:
        return None
    recv_ts = datetime.fromisoformat(str(recv_raw).replace("Z", "+00:00"))
    seq = int(obj.get("seq") or 0)
    encoding = obj.get("encoding")
    payload: Any
    if encoding == "b64" or obj.get("payload_b64"):
        payload = base64.b64decode(obj["payload_b64"])
    elif "payload_json" in obj:
        payload = obj["payload_json"]
        if not isinstance(payload, dict):
            return None
    else:
        payload = obj.get("payload")
    return BronzeRecord(
        path=path,
        recv_ts=recv_ts,
        seq=seq,
        topic=topic,
        provider=str(obj.get("provider") or provider),
        payload=payload,
        raw_line=line,
        encoding=str(encoding) if encoding else None,
        key=str(obj["key"]) if obj.get("key") else None,
        conn_id=str(obj["conn_id"]) if obj.get("conn_id") else None,
    )


def _file_is_monotonic(path: Path) -> bool:
    """Single pass: True if non-skipped (recv_ts, seq) keys are non-decreasing."""
    prov = path.parent.name.upper()
    prev_key: tuple[datetime, int] | None = None
    for line in _open_lines(path):
        rec = _parse_line(path, line, prov)
        if rec is None:
            continue
        key = (rec.recv_ts, rec.seq)
        if prev_key is not None and key < prev_key:
            return False
        prev_key = key
    return True


def _iter_file_records(path: Path) -> Iterator[BronzeRecord]:
    """Yield records for one file. If (recv_ts, seq) is not monotonic, sort that file only."""
    prov = path.parent.name.upper()
    if _file_is_monotonic(path):
        for line in _open_lines(path):
            rec = _parse_line(path, line, prov)
            if rec is not None:
                yield rec
        return
    rows: list[BronzeRecord] = []
    for line in _open_lines(path):
        rec = _parse_line(path, line, prov)
        if rec is not None:
            rows.append(rec)
    rows.sort(key=lambda r: (r.recv_ts, r.seq))
    yield from rows


def iter_bronze_merged(
    bronze_root: Path,
    session_date: str,
    *,
    provider: str = "all",
) -> Iterator[BronzeRecord]:
    """Streaming k-way merge of per-file iterators keyed by (recv_ts, seq)."""
    paths = iter_bronze_files(bronze_root, session_date, provider)
    if not paths:
        return
        yield  # pragma: no cover — make this a generator
    iters = [_iter_file_records(p) for p in paths]
    yield from heapq.merge(*iters, key=lambda r: (r.recv_ts, r.seq))


def load_bronze_sorted(
    bronze_root: Path,
    session_date: str,
    *,
    provider: str = "all",
) -> list[BronzeRecord]:
    """Materialize merged stream (tests / small fixtures). Prefer iter_bronze_merged."""
    return list(iter_bronze_merged(bronze_root, session_date, provider=provider))


def _parse_conn_line(path: Path, line: bytes, provider: str) -> BronzeRecord | None:
    """Parse `_conn` control-plane lines (skipped by `_parse_line` / market merge)."""
    try:
        obj = orjson.loads(line)
    except orjson.JSONDecodeError:
        return None
    if not isinstance(obj, dict):
        return None
    topic = str(obj.get("topic") or "")
    if topic != "_conn" and not topic.startswith("_conn"):
        return None
    recv_raw = obj.get("recv_ts")
    if not recv_raw:
        return None
    recv_ts = datetime.fromisoformat(str(recv_raw).replace("Z", "+00:00"))
    seq = int(obj.get("seq") or 0)
    encoding = obj.get("encoding")
    if "payload_json" in obj and isinstance(obj["payload_json"], dict):
        payload: Any = obj["payload_json"]
    else:
        payload = obj.get("payload")
        if not isinstance(payload, dict):
            return None
    return BronzeRecord(
        path=path,
        recv_ts=recv_ts,
        seq=seq,
        topic="_conn",
        provider=str(obj.get("provider") or provider),
        payload=payload,
        raw_line=line,
        encoding=str(encoding) if encoding else None,
        key=str(obj["key"]) if obj.get("key") else None,
        conn_id=str(obj["conn_id"]) if obj.get("conn_id") else None,
    )


def iter_conn_records(
    bronze_root: Path,
    session_date: str,
    *,
    provider: str = "NEO",
) -> Iterator[BronzeRecord]:
    """Yield `_conn` bronze records (universe / refresh / token) for a session date."""
    paths = [
        p
        for p in iter_bronze_files(bronze_root, session_date, provider)
        if p.name.startswith("_conn")
    ]
    for path in paths:
        prov = path.parent.name.upper()
        for line in _open_lines(path):
            rec = _parse_conn_line(path, line, prov)
            if rec is not None:
                yield rec
