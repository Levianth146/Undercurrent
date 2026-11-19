"""Content-stable hashing helpers (exclude run-scoped / ephemeral fields).

Approved 2026-11-19: acceptance hashes must not embed run_id, git sha,
created_at, run timestamps, or DB/local serial ids. Keep config_hash.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

# Keys omitted at every nesting level. Keys starting with "_" are also omitted.
RUN_SCOPED_HASH_KEYS = frozenset(
    {
        "run_id",
        "git_sha",
        "git",
        "created_at",
        "updated_at",
        "event_id",
        "alert_id",
        "parent_alert_id",
        "opposite_alert_id",
        "fill_id",
        "metric_id",
        "log_id",
        "pull_event_ids",
        "_local_id",
    }
)


def is_run_scoped_key(key: Any) -> bool:
    s = str(key)
    return s.startswith("_") or s in RUN_SCOPED_HASH_KEYS


def norm_content(obj: Any) -> Any:
    """Normalize for JSON/content hashing; drop run-scoped keys (keep config_hash)."""
    if isinstance(obj, datetime):
        return obj.isoformat()
    if isinstance(obj, date) and not isinstance(obj, datetime):
        return obj.isoformat()
    if isinstance(obj, dict):
        return {k: norm_content(v) for k, v in sorted(obj.items()) if not is_run_scoped_key(k)}
    if isinstance(obj, list):
        return [norm_content(x) for x in obj]
    if isinstance(obj, tuple):
        return [norm_content(x) for x in obj]
    return obj
