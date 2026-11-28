"""Read-only lock status rows for the Ops pipeline view.

Same comparisons as scripts/verify_locks.py on its authoritative path (engine
stage_run.output_hashes vs docs/locks/hashes_lock.json, live MODULE_LOGIC_VERSION,
config_hash) plus the locked TCA hashes. Never recomputes engine outputs: a day
without stored hashes is reported as "unknown".
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection

from undercurrent.common.versions import MODULE_LOGIC_VERSION
from undercurrent.ops.stage_run import get_stage_run

LOCK_PATH = Path("docs") / "locks" / "hashes_lock.json"
_DAY_KEYS = (
    ("bars_hash", "bars"),
    ("metrics_alerts_hash", "foreign_a"),
    ("book_events_alerts_hash", "book_b"),
)
_SHORT = 12


def _short(v: Any) -> str | None:
    if v is None or v == "":
        return None
    s = str(v).removeprefix("sha256:")
    return s[:_SHORT]


def _version(v: Any) -> str | None:
    """'foreign-flow-v5' → 'v5' (module name is shown by the UI label)."""
    if v is None or v == "":
        return None
    return str(v).rsplit("-", 1)[-1]


def _row(
    kind: str,
    *,
    ref: str | None,
    expected: Any,
    actual: Any,
    display: Callable[[Any], str | None] = _short,
) -> dict[str, Any]:
    if actual is None or actual == "":
        status = "unknown"
    else:
        status = "match" if str(actual) == str(expected) else "mismatch"
    return {
        "kind": kind,
        "ref": ref,
        "status": status,
        "expected": display(expected),
        "actual": display(actual),
    }


def load_lock(root: Path | None = None) -> dict[str, Any] | None:
    path = (root or Path.cwd()) / LOCK_PATH
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return raw if isinstance(raw, dict) else None


def lock_status_rows(
    conn: Connection, lock: dict[str, Any], *, engine_config_hash: str | None
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if lock.get("config_hash"):
        rows.append(
            _row("config_hash", ref=None, expected=lock["config_hash"], actual=engine_config_hash)
        )
    for key, mod in (
        ("MODULE_LOGIC_BARS", "bars"),
        ("MODULE_LOGIC_A", "A"),
        ("MODULE_LOGIC_B", "B"),
    ):
        if key in lock:
            rows.append(
                _row(
                    "module_logic",
                    ref=mod,
                    expected=lock[key],
                    actual=MODULE_LOGIC_VERSION.get(mod),
                    display=_version,
                )
            )
    for ds in sorted(k for k in lock if re.fullmatch(r"\d{4}-\d{2}-\d{2}", k)):
        entry = lock.get(ds)
        if not isinstance(entry, dict):
            continue
        sr = get_stage_run(conn, session_date=date.fromisoformat(ds), stage="engine")
        stage_ok = bool(sr) and str(sr.get("status") or "") == "ok"  # type: ignore[union-attr]
        oh = sr.get("output_hashes") if sr else None
        hashes = oh if isinstance(oh, dict) else {}
        for key, kind in _DAY_KEYS:
            if not entry.get(key):
                continue
            row = _row(kind, ref=ds, expected=entry[key], actual=hashes.get(key))
            if sr and not stage_ok:
                row["status"] = "mismatch"
            rows.append(row)
    for key in sorted(k for k in lock if k.startswith("tca_order_")):
        oid = key.removeprefix("tca_order_")
        if not oid.isdigit():
            continue
        actual = conn.execute(
            text("SELECT tca->>'tca_hash' FROM exec.sim_order WHERE order_id = :o"),
            {"o": int(oid)},
        ).scalar()
        rows.append(_row("tca", ref=oid, expected=lock[key], actual=actual))
    return rows
