"""Decoded accepted-frame parquet cache (keyed by bronze hashes + decoder version).

Streaming only: ParquetWriter row groups of ~100k; never materialise a full day
as a Python list or a single pa.Table. Readers use ParquetFile.iter_batches().
"""

from __future__ import annotations

import hashlib
import json
import resource
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import orjson

from undercurrent.common.versions import DECODER_SCHEMA_VERSION
from undercurrent.ops.fingerprints import bronze_file_hashes

CACHE_ROOT = Path("cache/accepted")
META_NAME = "_meta.json"
# Smaller row groups keep peak RSS under 1.5 GB on full VN30 days (~0.8–1.0M frames).
ROW_GROUP_SIZE = 25_000
# Peak RSS hard budget for cache build / ingest / engine (MB).
PEAK_RSS_BUDGET_MB = 1536.0


def peak_rss_mb() -> float:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0


def cache_key(bronze_root: Path, session_date: str, *, provider: str = "NEO") -> str:
    files = bronze_file_hashes(bronze_root, session_date, provider=provider)
    payload = {
        "bronze": files,
        "decoder_schema_version": DECODER_SCHEMA_VERSION,
        "provider": provider.upper(),
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()[:24]


def cache_dir(session_date: str) -> Path:
    return CACHE_ROOT / session_date


def cache_parquet_path(session_date: str) -> Path:
    return cache_dir(session_date) / "accepted.parquet"


def cache_meta_path(session_date: str) -> Path:
    return cache_dir(session_date) / META_NAME


def is_cache_valid(
    bronze_root: Path, session_date: str, *, provider: str = "NEO"
) -> bool:
    meta_p = cache_meta_path(session_date)
    pq = cache_parquet_path(session_date)
    if not meta_p.is_file() or not pq.is_file():
        return False
    try:
        meta = json.loads(meta_p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    expect = cache_key(bronze_root, session_date, provider=provider)
    return bool(meta.get("cache_key") == expect)


def _schema() -> Any:
    import pyarrow as pa

    return pa.schema(
        [
            ("recv_ts", pa.timestamp("us", tz="UTC")),
            ("seq", pa.int64()),
            ("topic", pa.string()),
            ("provider", pa.string()),
            ("symbol", pa.string()),
            ("kind", pa.string()),
            ("payload_json", pa.binary()),
        ]
    )


def _flush_row_group(
    writer: Any,
    *,
    recv_ts: list[Any],
    seq: list[int],
    topic: list[str],
    provider: list[str],
    symbol: list[str | None],
    kind: list[str],
    payload_json: list[bytes],
) -> None:
    import pyarrow as pa

    if not recv_ts:
        return
    batch = pa.RecordBatch.from_arrays(
        [
            pa.array(recv_ts, type=pa.timestamp("us", tz="UTC")),
            pa.array(seq, type=pa.int64()),
            pa.array(topic, type=pa.string()),
            pa.array(provider, type=pa.string()),
            pa.array(symbol, type=pa.string()),
            pa.array(kind, type=pa.string()),
            pa.array(payload_json, type=pa.binary()),
        ],
        schema=_schema(),
    )
    writer.write_batch(batch)
    recv_ts.clear()
    seq.clear()
    topic.clear()
    provider.clear()
    symbol.clear()
    kind.clear()
    payload_json.clear()


class AcceptedCacheWriter:
    """Incremental ParquetWriter for tee-from-ingest (single decode pass).

    Lazily opens the writer on the first ``write_frame`` so a no-op pipeline
    (missing bronze) does not leave an empty parquet behind.
    """

    def __init__(
        self,
        session_date: str,
        *,
        bronze_root: Path,
        provider: str = "NEO",
        row_group_size: int = ROW_GROUP_SIZE,
    ) -> None:
        self.session_date = session_date
        self.bronze_root = bronze_root
        self.provider = provider.upper()
        self.row_group_size = row_group_size
        self.key = cache_key(bronze_root, session_date, provider=self.provider)
        self.path = cache_parquet_path(session_date)
        self._recv_ts: list[Any] = []
        self._seq: list[int] = []
        self._topic: list[str] = []
        self._prov: list[str] = []
        self._symbol: list[str | None] = []
        self._kind: list[str] = []
        self._payload_json: list[bytes] = []
        self.n_frames = 0
        self._writer: Any | None = None
        self._closed = False

    def _ensure_writer(self) -> Any:
        if self._writer is None:
            import pyarrow.parquet as pq

            out_dir = cache_dir(self.session_date)
            out_dir.mkdir(parents=True, exist_ok=True)
            self._writer = pq.ParquetWriter(self.path, _schema(), compression="zstd")
        return self._writer

    def write_frame(self, frame: dict[str, Any]) -> None:
        if self._closed:
            raise RuntimeError("AcceptedCacheWriter already closed")
        self._ensure_writer()
        self._recv_ts.append(frame["recv_ts"])
        self._seq.append(int(frame["seq"]))
        self._topic.append(str(frame["topic"]))
        self._prov.append(str(frame["provider"]))
        self._symbol.append(frame.get("symbol"))
        self._kind.append(str(frame["kind"]))
        self._payload_json.append(frame["payload_json"])
        self.n_frames += 1
        if len(self._recv_ts) >= self.row_group_size:
            _flush_row_group(
                self._writer,
                recv_ts=self._recv_ts,
                seq=self._seq,
                topic=self._topic,
                provider=self._prov,
                symbol=self._symbol,
                kind=self._kind,
                payload_json=self._payload_json,
            )

    def close(self) -> Path | None:
        if self._closed:
            return self.path if self.n_frames else None
        self._closed = True
        if self._writer is None:
            return None
        try:
            _flush_row_group(
                self._writer,
                recv_ts=self._recv_ts,
                seq=self._seq,
                topic=self._topic,
                provider=self._prov,
                symbol=self._symbol,
                kind=self._kind,
                payload_json=self._payload_json,
            )
        finally:
            self._writer.close()
        cache_meta_path(self.session_date).write_text(
            json.dumps(
                {
                    "cache_key": self.key,
                    "session_date": self.session_date,
                    "provider": self.provider,
                    "decoder_schema_version": DECODER_SCHEMA_VERSION,
                    "n_frames": self.n_frames,
                    "row_group_size": self.row_group_size,
                    "peak_rss_mb": round(peak_rss_mb(), 1),
                    "tee": True,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        return self.path


def accepted_frame_dict_from_snapshots(
    *,
    rec: Any,
    quote: Any,
    foreign: Any,
    future: Any,
) -> dict[str, Any]:
    """Build one cache row from already-validated pipeline snapshots."""
    from undercurrent.normalize.models import ForeignSnapshot, FutureSnapshot, QuoteSnapshot

    kind = "future" if future is not None else "quote"
    payload = {
        "quote": _dump_model(quote) if isinstance(quote, QuoteSnapshot) else None,
        "foreign": _dump_model(foreign) if isinstance(foreign, ForeignSnapshot) else None,
        "future": _dump_model(future) if isinstance(future, FutureSnapshot) else None,
    }
    sym = None
    if quote is not None:
        sym = quote.symbol
    elif future is not None:
        sym = future.symbol
    return {
        "recv_ts": rec.recv_ts,
        "seq": rec.seq,
        "topic": rec.topic,
        "provider": rec.provider,
        "symbol": sym,
        "kind": kind,
        "payload_json": orjson.dumps(payload),
    }


def write_accepted_frames_iter(
    session_date: str,
    *,
    bronze_root: Path,
    frames: Iterator[dict[str, Any]],
    provider: str = "NEO",
    row_group_size: int = ROW_GROUP_SIZE,
) -> Path:
    """Stream ``frames`` into zstd parquet via ParquetWriter row groups."""
    w = AcceptedCacheWriter(
        session_date,
        bronze_root=bronze_root,
        provider=provider,
        row_group_size=row_group_size,
    )
    for f in frames:
        w.write_frame(f)
    path = w.close()
    if path is None:
        raise RuntimeError(f"accepted cache write produced no frames for {session_date}")
    return path


def _dump_model(m: Any) -> dict[str, Any]:
    """model_dump with payload_hash as hex (bytes are not UTF-8 JSON)."""
    d = m.model_dump(mode="python")
    ph = d.get("payload_hash")
    if isinstance(ph, (bytes, bytearray)):
        d["payload_hash"] = bytes(ph).hex()
    out: dict[str, Any] = {}
    for k, v in d.items():
        if isinstance(v, datetime):
            out[k] = v.isoformat()
        elif isinstance(v, date) and not isinstance(v, datetime):
            out[k] = v.isoformat()
        elif isinstance(v, Decimal):
            out[k] = str(v)
        else:
            out[k] = v
    return out


_DECIMAL_KEYS = frozenset(
    {
        "last_px",
        "cum_val",
        "pct_change",
        "open_px",
        "high_px",
        "low_px",
        "ref_px",
        "ceil_px",
        "floor_px",
        "bid_px_1",
        "bid_px_2",
        "bid_px_3",
        "ask_px_1",
        "ask_px_2",
        "ask_px_3",
        "cum_buy_val",
        "cum_sell_val",
        "index_value",
        "change",
        "change_pct",
    }
)
_INT_KEYS = frozenset(
    {
        "last_vol",
        "cum_vol",
        "bid_qty_1",
        "bid_qty_2",
        "bid_qty_3",
        "ask_qty_1",
        "ask_qty_2",
        "ask_qty_3",
        "cum_buy_vol",
        "cum_sell_vol",
        "room_remaining",
        "room_total",
        "advances",
        "declines",
        "unchanged",
        "ceilings",
        "floors",
        "open_interest",
    }
)


def _as_decimal(val: Any) -> Decimal | None:
    """Restore dump → Decimal (keep exact VND / fractional strings)."""
    if val is None:
        return None
    if isinstance(val, Decimal):
        return val
    return Decimal(str(val))


def _coerce_construct_fields(data: dict[str, Any]) -> dict[str, Any]:
    """Reverse _dump_model coercions for slots construct (no pydantic)."""
    out = dict(data)
    ph = out.get("payload_hash")
    if isinstance(ph, str):
        out["payload_hash"] = bytes.fromhex(ph)
    for key in ("exchange_ts", "recv_ts"):
        v = out.get(key)
        if isinstance(v, str):
            out[key] = datetime.fromisoformat(v)
    sd = out.get("session_date")
    if isinstance(sd, str):
        out["session_date"] = date.fromisoformat(sd)
    for key in _DECIMAL_KEYS:
        if key in out and out[key] is not None:
            out[key] = _as_decimal(out[key])
    for key in _INT_KEYS:
        val = out.get(key)
        if val is None or isinstance(val, int):
            continue
        out[key] = int(val)
    qf = out.get("quality_flags")
    if qf is None:
        out["quality_flags"] = []
    return out


@dataclass(slots=True)
class QuoteSnap:
    """Cache→engine quote; fields validated once at cache write (pydantic dump)."""

    exchange_ts: datetime
    recv_ts: datetime
    symbol: str
    provider: str
    session_date: date
    phase: str
    ts_source: str
    payload_hash: bytes
    bronze_ref: str | None = None
    last_px: Decimal | None = None
    last_vol: int | None = None
    cum_vol: int | None = None
    cum_val: Decimal | None = None
    pct_change: Decimal | None = None
    open_px: Decimal | None = None
    high_px: Decimal | None = None
    low_px: Decimal | None = None
    ref_px: Decimal | None = None
    ceil_px: Decimal | None = None
    floor_px: Decimal | None = None
    bid_px_1: Decimal | None = None
    bid_qty_1: int | None = None
    bid_px_2: Decimal | None = None
    bid_qty_2: int | None = None
    bid_px_3: Decimal | None = None
    bid_qty_3: int | None = None
    ask_px_1: Decimal | None = None
    ask_qty_1: int | None = None
    ask_px_2: Decimal | None = None
    ask_qty_2: int | None = None
    ask_px_3: Decimal | None = None
    ask_qty_3: int | None = None
    quality_flags: list[str] = field(default_factory=list)


@dataclass(slots=True)
class ForeignSnap:
    exchange_ts: datetime
    recv_ts: datetime
    symbol: str
    provider: str
    session_date: date
    ts_source: str
    payload_hash: bytes
    bronze_ref: str | None = None
    cum_buy_vol: int | None = None
    cum_sell_vol: int | None = None
    cum_buy_val: Decimal | None = None
    cum_sell_val: Decimal | None = None
    room_remaining: int | None = None
    room_total: int | None = None
    quality_flags: list[str] = field(default_factory=list)


@dataclass(slots=True)
class FutureSnap:
    exchange_ts: datetime
    recv_ts: datetime
    symbol: str
    provider: str
    session_date: date
    ts_source: str
    payload_hash: bytes
    bronze_ref: str | None = None
    underlying: str | None = None
    last_px: Decimal | None = None
    cum_vol: int | None = None
    cum_val: Decimal | None = None
    open_interest: int | None = None
    bid_px_1: Decimal | None = None
    bid_qty_1: int | None = None
    ask_px_1: Decimal | None = None
    ask_qty_1: int | None = None
    quality_flags: list[str] = field(default_factory=list)


_SNAP_BY_KIND: dict[str, type] = {
    "quote": QuoteSnap,
    "foreign": ForeignSnap,
    "future": FutureSnap,
}
_SNAP_FIELDS: dict[str, frozenset[str]] = {
    k: frozenset(cls.__dataclass_fields__)  # type: ignore[attr-defined]
    for k, cls in _SNAP_BY_KIND.items()
}


def _load_model(kind: str, raw: dict[str, Any] | None) -> Any:
    """Rebuild a slots snapshot from cache JSON (validated at write time).

    Hot path: no pydantic. Coerce dump types → float/datetime/bytes, then
    construct a ``__slots__`` dataclass. Engine code duck-types attribute access.
    """
    if not raw:
        return None
    cls = _SNAP_BY_KIND[kind]
    data = _coerce_construct_fields(raw)  # mutates a shallow copy inside
    allowed = _SNAP_FIELDS[kind]
    return cls(**{k: v for k, v in data.items() if k in allowed})


def iter_accepted_frame_dicts_from_bronze(
    bronze_root: Path,
    session_date: str,
    *,
    provider: str = "NEO",
    records: Iterator[Any] | None = None,
) -> Iterator[dict[str, Any]]:
    """Yield accepted-frame dicts from bronze without buffering the day."""
    from undercurrent.dq.state import IngestState
    from undercurrent.normalize.models import ForeignSnapshot, FutureSnapshot, QuoteSnapshot
    from undercurrent.providers.neo.mapper import apply_rest_snapshot_oi, is_futures_oi_snapshot
    from undercurrent.store.bronze_reader import iter_bronze_merged
    from undercurrent.store.pipeline import _handle_neo_bin

    state = IngestState()
    issues: list[Any] = []
    # Scratch lists reused per frame (cleared every frame after yield).
    quotes: list[Any] = []
    foreigns: list[Any] = []
    indexes: list[Any] = []
    futures: list[Any] = []
    d = date.fromisoformat(session_date)
    stream = records if records is not None else iter_bronze_merged(
        bronze_root, session_date, provider=provider
    )

    for rec in stream:
        # Mirror pipeline: REST futures OI updates IngestState before later stockInfo.
        if isinstance(rec.payload, dict) and (
            "rest" in rec.topic.lower() or rec.topic == "rest_snapshot"
        ):
            if is_futures_oi_snapshot(rec.payload):
                apply_rest_snapshot_oi(rec.payload, recv_ts=rec.recv_ts, state=state)
            continue
        if not isinstance(rec.payload, (bytes, bytearray)):
            continue
        quotes.clear()
        foreigns.clear()
        indexes.clear()
        futures.clear()
        _handle_neo_bin(rec, state, issues, quotes, foreigns, indexes, futures, d)
        if not quotes and not futures:
            continue
        quote = quotes[-1] if quotes else None
        foreign = foreigns[-1] if foreigns else None
        future = futures[-1] if futures else None
        kind = "future" if future is not None else "quote"
        payload = {
            "quote": _dump_model(quote) if isinstance(quote, QuoteSnapshot) else None,
            "foreign": _dump_model(foreign) if isinstance(foreign, ForeignSnapshot) else None,
            "future": _dump_model(future) if isinstance(future, FutureSnapshot) else None,
        }
        sym = None
        if quote is not None:
            sym = quote.symbol
        elif future is not None:
            sym = future.symbol
        yield {
            "recv_ts": rec.recv_ts,
            "seq": rec.seq,
            "topic": rec.topic,
            "provider": rec.provider,
            "symbol": sym,
            "kind": kind,
            "payload_json": orjson.dumps(payload),
        }
        # Bound DQ issue list growth (not needed for cache payload).
        if len(issues) > 1000:
            issues.clear()


def write_accepted_cache_from_bronze(
    bronze_root: Path,
    session_date: str,
    *,
    provider: str = "NEO",
    records: Iterator[Any] | None = None,
    row_group_size: int = ROW_GROUP_SIZE,
) -> Path:
    """Rebuild accepted cache by streaming bronze → ParquetWriter (no full-day list)."""
    return write_accepted_frames_iter(
        session_date,
        bronze_root=bronze_root,
        frames=iter_accepted_frame_dicts_from_bronze(
            bronze_root, session_date, provider=provider, records=records
        ),
        provider=provider,
        row_group_size=row_group_size,
    )


def iter_accepted_snapshots(
    session_date: str,
    *,
    batch_size: int = ROW_GROUP_SIZE,
) -> Iterator[tuple[datetime, Any, Any, Any]]:
    """Yield (recv_ts, quote|None, foreign|None, future|None) via iter_batches()."""
    import pyarrow.parquet as pq

    pf = pq.ParquetFile(cache_parquet_path(session_date))
    for batch in pf.iter_batches(batch_size=batch_size):
        cols = batch.to_pydict()
        n = len(cols["recv_ts"])
        recv_list = cols["recv_ts"]
        payload_list = cols["payload_json"]
        for i in range(n):
            payload = orjson.loads(payload_list[i])
            quote = _load_model("quote", payload.get("quote"))
            foreign = _load_model("foreign", payload.get("foreign"))
            future = _load_model("future", payload.get("future"))
            yield recv_list[i], quote, foreign, future
