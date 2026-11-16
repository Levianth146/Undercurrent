"""Deterministic run_id + config_hash (FR-014)."""

from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path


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


def config_hash(*paths: Path) -> str:
    """sha256 of concatenated config file bytes (analytics + market_rules)."""
    h = hashlib.sha256()
    for p in paths:
        h.update(p.read_bytes())
    return h.hexdigest()


def make_run_id(*, mode: str, session_date: str, git: str, cfg_hash: str) -> str:
    return f"{mode}-{session_date}-{git[:12]}-{cfg_hash[:12]}"


def bars_hash(rows: list[dict[str, object]]) -> str:
    """Canonical SHA-256 over ordered bar dicts."""
    h = hashlib.sha256()
    for row in rows:
        # stable key order
        parts = []
        for k in sorted(row.keys()):
            parts.append(f"{k}={row[k]!r}")
        h.update(("|".join(parts) + "\n").encode())
    return "sha256:" + h.hexdigest()
