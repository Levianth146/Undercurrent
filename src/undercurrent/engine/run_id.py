"""Deterministic run_id + config_hash (FR-014)."""

from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path
from typing import Any


def git_sha(*, repo_root: Path | None = None) -> str:
    """Return short git SHA or UNKNOWN when unavailable."""
    root = repo_root or Path.cwd()
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=root,
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        return out[:12] if out else "UNKNOWN"
    except (subprocess.CalledProcessError, FileNotFoundError, OSError):
        return "UNKNOWN"


def _is_market_rules_path(path: Path) -> bool:
    name = path.name.lower()
    return name == "market_rules.yaml" or name.endswith("_market_rules.yaml")


def market_rules_hash_bytes(path: Path) -> bytes:
    """Canonical market_rules bytes for engine config_hash — holidays omitted.

    Holidays change yearly and must not invalidate historical session hashes.
    Per-day fingerprints carry ``is_trading_day(D)`` instead (FORMULAS LIMITATIONS).
    """
    import yaml

    data: Any = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if isinstance(data, dict):
        data = {k: v for k, v in data.items() if k != "holidays"}
    return yaml.dump(data, sort_keys=True, default_flow_style=False).encode("utf-8")


def phase_tables_hash_bytes(path: Path) -> bytes:
    """Hash of session phase tables used for a day (excludes holidays)."""
    import yaml

    data: Any = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        return b""
    subset = {
        k: data[k]
        for k in ("sessions", "continuous_phases", "timezone")
        if k in data
    }
    return yaml.dump(subset, sort_keys=True, default_flow_style=False).encode("utf-8")


def config_hash(*paths: Path) -> str:
    """sha256 of analytics + market_rules WITHOUT the holidays list.

    See ``market_rules_hash_bytes`` / FORMULAS LIMITATIONS — holidays belong in
    the per-day fingerprint via ``is_trading_day(D)``, not the engine config id.
    """
    h = hashlib.sha256()
    for p in paths:
        if _is_market_rules_path(p):
            h.update(market_rules_hash_bytes(p))
        else:
            h.update(p.read_bytes())
    return h.hexdigest()


def make_run_id(*, mode: str, session_date: str, git: str, cfg_hash: str) -> str:
    return f"{mode}-{session_date}-{git[:12]}-{cfg_hash[:12]}"


# Content-hash serialization scheme recorded in docs/locks/hashes_lock.json ("hash_scheme").
# 1: bars_hash over ``repr`` of in-memory values (path-dependent: Decimal vs float).
# 2: bars_hash over canonical values — reused (DB) and fresh bars hash identically.
HASH_SCHEME = 2

# analytics.bar NUMERIC(·,2) columns (docs/schema.sql); the DB stores them at 2 dp.
_BAR_NUMERIC_2DP = frozenset({"last_px", "mid_px", "val", "f_buy_val", "f_sell_val"})


def _canon_bar_value(key: str, v: object) -> object:
    """Canonical JSON-able value matching what analytics.bar persists for ``key``."""
    from datetime import UTC, date, datetime
    from decimal import ROUND_HALF_UP, Decimal

    if v is None or isinstance(v, (bool, str)):
        return v
    if isinstance(v, datetime):
        return v.astimezone(UTC).isoformat()
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, (list, tuple)):
        return [_canon_bar_value(key, x) for x in v]
    if isinstance(v, (int, float, Decimal)):
        if key in _BAR_NUMERIC_2DP:
            dec = v if isinstance(v, Decimal) else Decimal(repr(v))
            return str(dec.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
        if isinstance(v, int) or (isinstance(v, Decimal) and v == v.to_integral_value()):
            return int(v)
        f = float(v)
        return int(f) if f.is_integer() else repr(f)
    return repr(v)


def bars_hash(rows: list[dict[str, object]]) -> str:
    """Canonical SHA-256 over bar dicts (hash scheme 2, see ``HASH_SCHEME``).

    Path-independent: values are canonicalised to what analytics.bar stores
    (NUMERIC(·,2) → 2-dp string, timestamps → UTC ISO, integral numbers → int,
    DOUBLE → ``repr(float)``) and rows are ordered by (symbol, bar_sec, bar_end UTC),
    so bars reused from the DB hash the same as freshly built bars.
    Omits run-scoped keys (run_id, git, created_at, serial ids); keeps config_hash.
    """
    import json

    from undercurrent.common.content_hash import is_run_scoped_key

    canon = [
        {str(k): _canon_bar_value(str(k), v) for k, v in row.items() if not is_run_scoped_key(k)}
        for row in rows
    ]
    canon.sort(
        key=lambda r: (str(r.get("symbol")), int(str(r.get("bar_sec") or 0)), str(r.get("bar_end")))
    )
    h = hashlib.sha256()
    for row in canon:
        h.update((json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n").encode())
    return "sha256:" + h.hexdigest()
