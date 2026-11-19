"""Decoded accepted-frame parquet cache (keyed by bronze hashes + decoder version).

Streaming only: ParquetWriter row groups of ~100k; never materialise a full day
as a Python list or a single pa.Table. Readers use ParquetFile.iter_batches().
"""

from __future__ import annotations

import hashlib
import json
import resource
from collections.abc import Iterator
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


def write_accepted_frames_iter(
    session_date: str,
    *,
    bronze_root: Path,
    frames: Iterator[dict[str, Any]],
    provider: str = "NEO",
    row_group_size: int = ROW_GROUP_SIZE,
) -> Path:
    """Stream ``frames`` into zstd parquet via ParquetWriter row groups."""
    import pyarrow.parquet as pq

    key = cache_key(bronze_root, session_date, provider=provider)
    out_dir = cache_dir(session_date)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = cache_parquet_path(session_date)
    recv_ts: list[Any] = []
    seq: list[int] = []
    topic: list[str] = []
    prov: list[str] = []
    symbol: list[str | None] = []
    kind: list[str] = []
    payload_json: list[bytes] = []
    n_frames = 0

    writer = pq.ParquetWriter(path, _schema(), compression="zstd")
    try:
        for f in frames:
            recv_ts.append(f["recv_ts"])
            seq.append(int(f["seq"]))
            topic.append(str(f["topic"]))
            prov.append(str(f["provider"]))
            symbol.append(f.get("symbol"))
            kind.append(str(f["kind"]))
            payload_json.append(f["payload_json"])
            n_frames += 1
            if len(recv_ts) >= row_group_size:
                _flush_row_group(
                    writer,
                    recv_ts=recv_ts,
                    seq=seq,
                    topic=topic,
                    provider=prov,
                    symbol=symbol,
                    kind=kind,
                    payload_json=payload_json,
                )
        _flush_row_group(
            writer,
            recv_ts=recv_ts,
            seq=seq,
            topic=topic,
            provider=prov,
            symbol=symbol,
            kind=kind,
            payload_json=payload_json,
        )
    finally:
        writer.close()

    cache_meta_path(session_date).write_text(
        json.dumps(
            {
                "cache_key": key,
                "session_date": session_date,
                "provider": provider.upper(),
                "decoder_schema_version": DECODER_SCHEMA_VERSION,
                "n_frames": n_frames,
                "row_group_size": row_group_size,
                "peak_rss_mb": round(peak_rss_mb(), 1),
            },
            indent=2,
        ),
        encoding="utf-8",
    )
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


def _coerce_construct_fields(data: dict[str, Any]) -> dict[str, Any]:
    """Reverse _dump_model coercions for model_construct (no validation)."""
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
        val = out.get(key)
        if val is None or isinstance(val, Decimal):
            continue
        out[key] = Decimal(str(val))
    for key in _INT_KEYS:
        val = out.get(key)
        if val is None or isinstance(val, int):
            continue
        out[key] = int(val)
    qf = out.get("quality_flags")
    if qf is None:
        out["quality_flags"] = []
    return out


def _load_model(cls: Any, raw: dict[str, Any] | None) -> Any:
    """Rebuild snapshot with the same validators as the bronze/decode path.

    Cache rows were validated at write time, but model_construct skips Decimal /
    default / tz coercion that model_validate applies — that can drift Module A/B
    hashes. Always re-validate after reversing the JSON dump coercions.
    """
    if not raw:
        return None
    return cls.model_validate(_coerce_construct_fields(dict(raw)))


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

    from undercurrent.normalize.models import ForeignSnapshot, FutureSnapshot, QuoteSnapshot

    pf = pq.ParquetFile(cache_parquet_path(session_date))
    for batch in pf.iter_batches(batch_size=batch_size):
        cols = batch.to_pydict()
        n = len(cols["recv_ts"])
        for i in range(n):
            payload = orjson.loads(cols["payload_json"][i])
            quote = _load_model(QuoteSnapshot, payload.get("quote"))
            foreign = _load_model(ForeignSnapshot, payload.get("foreign"))
            future = _load_model(FutureSnapshot, payload.get("future"))
            yield cols["recv_ts"][i], quote, foreign, future
