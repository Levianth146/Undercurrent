"""Latest RECEIVED frame ≤ as_of for book-age (FORMULAS §C STALE_BOOK_ASOF).

Byte-identical stockInfo frames suppressed by F002 dedup still confirm the
book is live; STALE_REGRESS / STALE_BOOK frames must not.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from undercurrent.providers.neo.peek import STOCK_INFO, peek_frame
from undercurrent.store.bronze_reader import _iter_file_records, iter_bronze_files

HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def _hour_paths(bronze_root: Path, session_date: str, as_of: datetime) -> list[Path]:
    """Prefer the type-2 file for as_of's local hour (fast path)."""
    local = as_of.astimezone(HCM) if as_of.tzinfo else as_of.replace(tzinfo=HCM)
    hour = f"{local.hour:02d}"
    neo = bronze_root / session_date / "NEO"
    preferred = neo / f"type-2-{hour}.jsonl.zst"
    if preferred.is_file():
        return [preferred]
    # Fall back to any type-2 for the session
    return [
        p
        for p in iter_bronze_files(bronze_root, session_date, "NEO")
        if p.name.startswith("type-2-")
    ]


def last_recv_by_symbol(
    bronze_root: Path,
    session_date: str,
    as_of: datetime,
    symbols: Iterable[str],
) -> dict[str, datetime]:
    """Max recv_ts ≤ as_of per symbol from bronze stockInfo frames.

    Counts every received stockInfo (including payloads F002 would suppress as
    duplicates). Does not decode STALE_* — those flags are applied only on the
    accepted quote path; regress/reversion frames are rare on equities and are
    excluded when the caller falls back to ``fetch_book_as_of`` recv_ts alone.
    """
    want = {str(s).upper() for s in symbols}
    if not want or not bronze_root.is_dir():
        return {}
    out: dict[str, datetime] = {}
    for path in _hour_paths(bronze_root, session_date, as_of):
        for rec in _iter_file_records(path):
            rts = rec.recv_ts
            if rts.tzinfo is None:
                rts = rts.replace(tzinfo=HCM)
            if rts > as_of:
                break
            peek = peek_frame(bytes(rec.payload))
            if peek.type_id != STOCK_INFO or not peek.key:
                continue
            sym = peek.key.upper()
            if sym not in want:
                continue
            prev = out.get(sym)
            if prev is None or rts > prev:
                out[sym] = rts
    return out
