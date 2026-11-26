"""Input fingerprints for ingest / engine cycle stages."""

from __future__ import annotations

import hashlib
import json
import os
from datetime import date
from pathlib import Path
from typing import Any

from sqlalchemy.engine import Connection

from undercurrent.common.versions import DECODER_SCHEMA_VERSION, MODULE_LOGIC_VERSION
from undercurrent.engine.run_id import config_hash
from undercurrent.store.bronze_reader import iter_bronze_files

_CHUNK = 8 * 1024 * 1024  # 8 MiB
FINGERPRINT_CACHE_ROOT = Path("cache/fingerprints")


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file_streamed(path: Path, *, chunk_size: int = _CHUNK) -> str:
    """Stream file bytes into sha256 (never read_bytes() of the whole file)."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _fingerprint_cache_path(session_date: str) -> Path:
    return FINGERPRINT_CACHE_ROOT / f"{session_date}.json"


def _load_fp_cache(session_date: str) -> dict[str, Any]:
    p = _fingerprint_cache_path(session_date)
    if not p.is_file():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _save_fp_cache(session_date: str, cache: dict[str, Any]) -> None:
    FINGERPRINT_CACHE_ROOT.mkdir(parents=True, exist_ok=True)
    path = _fingerprint_cache_path(session_date)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(cache, sort_keys=True, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def bronze_file_hashes(
    bronze_root: Path, session_date: str, *, provider: str = "all"
) -> dict[str, str]:
    """Map relative path → sha256; stream 8 MiB chunks; cache by (rel, size, mtime_ns)."""
    cache = _load_fp_cache(session_date)
    raw_files = cache.get("files")
    files_cache: dict[str, Any] = dict(raw_files) if isinstance(raw_files, dict) else {}
    out: dict[str, str] = {}
    dirty = False
    for p in iter_bronze_files(bronze_root, session_date, provider):
        rel = str(p.relative_to(bronze_root)) if p.is_relative_to(bronze_root) else p.name
        st = p.stat()
        size = int(st.st_size)
        mtime_ns = int(getattr(st, "st_mtime_ns", int(st.st_mtime * 1e9)))
        prev = files_cache.get(rel)
        if (
            isinstance(prev, dict)
            and int(prev.get("size", -1)) == size
            and int(prev.get("mtime_ns", -1)) == mtime_ns
            and isinstance(prev.get("sha256"), str)
        ):
            out[rel] = prev["sha256"]
            continue
        digest = _sha256_file_streamed(p)
        out[rel] = digest
        files_cache[rel] = {"size": size, "mtime_ns": mtime_ns, "sha256": digest}
        dirty = True
    # Drop cache entries for files that disappeared
    live = set(out)
    for stale in [k for k in files_cache if k not in live]:
        # Only drop if this provider pass would have seen them (path prefix).
        if provider.upper() == "ALL" or stale.upper().startswith(provider.upper() + "/"):
            del files_cache[stale]
            dirty = True
    if dirty or cache.get("files") is None:
        _save_fp_cache(session_date, {"session_date": session_date, "files": files_cache})
    return out


def ingest_fingerprint(bronze_root: Path, session_date: str, *, provider: str = "all") -> str:
    files = bronze_file_hashes(bronze_root, session_date, provider=provider)
    payload = {
        "bronze": files,
        "decoder_schema_version": DECODER_SCHEMA_VERSION,
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return "sha256:" + _sha256_hex(raw)


def silver_fingerprint(conn: Connection, session_date: date) -> str:
    """Cheap silver identity: counts + max exchange_ts per table for the date."""
    from sqlalchemy import text

    parts: list[str] = []
    for table in (
        "mkt.quote_snapshot",
        "flow.foreign_snapshot",
        "mkt.index_snapshot",
        "deriv.future_snapshot",
    ):
        row = conn.execute(
            text(
                f"""
                SELECT COUNT(*)::bigint AS n,
                       COALESCE(MAX(exchange_ts)::text, '') AS mx
                FROM {table}
                WHERE session_date = :d
                """
            ),
            {"d": session_date},
        ).mappings().one()
        parts.append(f"{table}:{row['n']}:{row['mx']}")
    return "sha256:" + _sha256_hex("|".join(parts).encode())


def ledger_state_hash(
    conn: Connection,
    *,
    session_date: date,
    portfolio_id: int | None = None,
) -> str:
    """Opening portfolio for D + user (non-research) sim orders dated D."""
    from sqlalchemy import text

    pid = portfolio_id
    if pid is None:
        row = conn.execute(
            text(
                """
                SELECT portfolio_id FROM risk.portfolio
                WHERE code = 'sim_default' LIMIT 1
                """
            )
        ).first()
        pid = int(row[0]) if row else 0

    cash = conn.execute(
        text("SELECT cash_vnd::text FROM risk.portfolio WHERE portfolio_id = :p"),
        {"p": pid},
    ).scalar()
    holds = conn.execute(
        text(
            """
            SELECT symbol, qty, qty_settled
            FROM risk.position
            WHERE portfolio_id = :p
            ORDER BY symbol
            """
        ),
        {"p": pid},
    ).mappings().all()
    orders = conn.execute(
        text(
            """
            SELECT order_id, symbol, side, qty, status, decision_ts::text
            FROM exec.sim_order
            WHERE portfolio_id = :p
              AND COALESCE(research_mode, FALSE) = FALSE
              AND (decision_ts AT TIME ZONE 'Asia/Ho_Chi_Minh')::date = :d
            ORDER BY order_id
            """
        ),
        {"p": pid, "d": session_date},
    ).mappings().all()
    payload = {
        "portfolio_id": pid,
        "cash": cash,
        "holdings": [dict(h) for h in holds],
        "orders": [dict(o) for o in orders],
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode()
    return "sha256:" + _sha256_hex(raw)


# σ_d uses n_sessions+1 closes (default 61); ADV20 uses 20 value_vnd rows — hash the union.
_ADV_SIGMA_WINDOW_BARS = 61


def adv_sigma_window_hash(conn: Connection, *, session_date: date, symbols: list[str]) -> str:
    """Hash of ADV20/σ input window (SSI daily bars strictly before session_date).

    Only the last ``_ADV_SIGMA_WINDOW_BARS`` prior SSI bars per symbol are hashed
    (same horizon as ``load_sigma_d_by_symbol``). Presence and values both matter:
    inserting/updating/deleting any bar inside that window must change this digest.
    """
    from sqlalchemy import text

    if not symbols:
        return "sha256:" + _sha256_hex(b"empty")
    rows = conn.execute(
        text(
            """
            WITH ranked AS (
              SELECT symbol, session_date::text AS session_date,
                     close_px::text AS close_px, volume, value_vnd::text AS value_vnd,
                     ROW_NUMBER() OVER (
                       PARTITION BY symbol ORDER BY session_date DESC
                     ) AS rn
              FROM ref.daily_bar
              WHERE provider = 'SSI'
                AND session_date < :d
                AND symbol = ANY(:syms)
            )
            SELECT symbol, session_date, close_px, volume, value_vnd
            FROM ranked
            WHERE rn <= :lim
            ORDER BY symbol, session_date
            """
        ),
        {"d": session_date, "syms": symbols, "lim": _ADV_SIGMA_WINDOW_BARS},
    ).mappings().all()
    raw = json.dumps([dict(r) for r in rows], sort_keys=True, separators=(",", ":")).encode()
    return "sha256:" + _sha256_hex(raw)


def engine_fingerprint(
    conn: Connection,
    *,
    session_date: date,
    bronze_root: Path,
    analytics_path: Path,
    market_rules_path: Path,
    portfolio_id: int | None = None,
    equity_symbols: list[str] | None = None,
) -> str:
    from undercurrent.engine.run_id import phase_tables_hash_bytes
    from undercurrent.market_rules import is_trading_day

    chash = config_hash(analytics_path, market_rules_path)
    silver_fp = silver_fingerprint(conn, session_date)
    ledger_fp = ledger_state_hash(conn, session_date=session_date, portfolio_id=portfolio_id)
    # Prefer conn universe equities; fall back to empty → hash empty window
    syms = equity_symbols or []
    adv_fp = adv_sigma_window_hash(conn, session_date=session_date, symbols=syms)
    # bronze hash still matters for accepted-cache key / silver rebuild path
    bronze = bronze_file_hashes(bronze_root, session_date.isoformat(), provider="NEO")
    # Holidays are excluded from config_hash; pin the calendar bit + phase tables
    # for this session_date so adding an unrelated future holiday does not dirty D.
    phase_fp = "sha256:" + _sha256_hex(phase_tables_hash_bytes(market_rules_path))
    payload: dict[str, Any] = {
        "silver": silver_fp,
        "config_hash": chash,
        "module_logic": MODULE_LOGIC_VERSION,
        "ledger_state_hash": ledger_fp,
        "adv_sigma_window_hash": adv_fp,
        "bronze_neo": bronze,
        "decoder_schema_version": DECODER_SCHEMA_VERSION,
        "is_trading_day": bool(is_trading_day(session_date)),
        "phase_tables_hash": phase_fp,
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return "sha256:" + _sha256_hex(raw)


def ssi_fingerprint(bronze_root: Path, session_date: str) -> str:
    files = bronze_file_hashes(bronze_root, session_date, provider="SSI")
    payload = {"bronze_ssi": files}
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return "sha256:" + _sha256_hex(raw)


ENGINE_INPUT_KEYS: tuple[str, ...] = (
    "config_hash",
    "bronze_neo_fp",
    "adv_sigma_window_hash",
    "ledger_state_hash",
)


def engine_input_block(
    conn: Connection,
    *,
    session_date: date,
    bronze_root: Path,
    bronze_neo_fp: str,
    config_hash: str,
    portfolio_id: int | None = None,
) -> dict[str, str]:
    """Per-day engine inputs recorded next to output hashes (stage_run + hashes_lock.json).

    Lets verify_locks attribute a content-hash drift to changed inputs
    (INPUTS_CHANGED) vs. changed logic on identical inputs (LOGIC_DRIFT).
    ``bronze_neo_fp`` / ``config_hash`` come from the engine run itself; the σ/ADV
    window and ledger hashes are the same digests the engine fingerprint uses.
    """
    from undercurrent.bars.grid import read_conn_universe

    detail = read_conn_universe(bronze_root, session_date.isoformat())
    eqs = [str(x).upper() for x in (detail or {}).get("equities") or []]
    return {
        "config_hash": config_hash,
        "bronze_neo_fp": bronze_neo_fp,
        "adv_sigma_window_hash": adv_sigma_window_hash(
            conn, session_date=session_date, symbols=eqs
        ),
        "ledger_state_hash": ledger_state_hash(
            conn, session_date=session_date, portfolio_id=portfolio_id
        ),
    }
