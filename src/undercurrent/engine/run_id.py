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


def bars_hash(rows: list[dict[str, object]]) -> str:
    """Canonical SHA-256 over ordered bar dicts.

    Omits run-scoped keys (run_id, git, created_at, serial ids); keeps config_hash.
    Serialization of remaining fields is unchanged (``!r``) so existing bar locks
    stay stable when no run-scoped keys are present.
    """
    from undercurrent.common.content_hash import is_run_scoped_key

    h = hashlib.sha256()
    for row in rows:
        parts = []
        for k in sorted(row.keys()):
            if is_run_scoped_key(k):
                continue
            parts.append(f"{k}={row[k]!r}")
        h.update(("|".join(parts) + "\n").encode())
    return "sha256:" + h.hexdigest()
