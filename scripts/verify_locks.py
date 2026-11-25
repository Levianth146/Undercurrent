#!/usr/bin/env python3
"""Verify bars/A/B content hashes vs docs/locks/hashes_lock.json.

Gates (all must pass before reporting Verify: pass):
1. Every checked date has ops.stage_run(engine).status == 'ok'
2. Optional engine subprocess exit code == 0 when --run-engine is set
3. bars_hash / metrics_alerts_hash / book_events_alerts_hash match the lock
4. PULL / REPRICE counts match docs/locks/baseline.md table when present
5. Live MODULE_LOGIC_VERSION matches lock MODULE_LOGIC_A / MODULE_LOGIC_B;
   content-hash drift while MODULE_LOGIC is unchanged → FAIL (bump + owner
   approval required before re-lock)

Never report pass on leftover table rows while stage_run is error/running.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import date
from pathlib import Path
from typing import Any

from sqlalchemy import text

from undercurrent.common.settings import get_settings
from undercurrent.common.versions import MODULE_LOGIC_VERSION
from undercurrent.engine.run_id import config_hash
from undercurrent.ops.stage_run import get_stage_run
from undercurrent.store.db import make_engine
from undercurrent.store.repositories import (
    book_events_alerts_hash,
    load_bars_for_config,
    metrics_alerts_hash,
)

ROOT = Path(__file__).resolve().parents[1]
LOCK_PATH = ROOT / "docs" / "locks" / "hashes_lock.json"
BASELINE_PATH = ROOT / "docs" / "locks" / "baseline.md"


def _load_locks() -> dict[str, Any]:
    return json.loads(LOCK_PATH.read_text(encoding="utf-8"))


def _check_module_logic(locks: dict[str, Any]) -> list[str]:
    """Fail when lock MODULE_LOGIC_* ≠ live MODULE_LOGIC_VERSION."""
    failures: list[str] = []
    for key, mod in (("MODULE_LOGIC_A", "A"), ("MODULE_LOGIC_B", "B")):
        locked = locks.get(key)
        if locked is None:
            continue
        live = MODULE_LOGIC_VERSION.get(mod)
        if str(locked) != str(live):
            failures.append(
                f"{key}: live={live!r} lock={locked!r} "
                "(bump versions.py and lock together after owner approval)"
            )
    return failures


def _hash_drift_while_logic_unchanged(
    *,
    day: str,
    key: str,
    got: str | None,
    expect: str | None,
    locks: dict[str, Any],
) -> str | None:
    """Content hash drifted but MODULE_LOGIC still matches lock → explicit FAIL reason."""
    if not expect or got == expect:
        return None
    # Which module owns this hash key
    mod_key = (
        "MODULE_LOGIC_A"
        if key == "metrics_alerts_hash"
        else "MODULE_LOGIC_B"
        if key == "book_events_alerts_hash"
        else None
    )
    if mod_key is None:
        return f"{day}: {key} mismatch"
    locked = locks.get(mod_key)
    live = MODULE_LOGIC_VERSION.get("A" if mod_key.endswith("_A") else "B")
    if locked is not None and str(locked) == str(live):
        return (
            f"{day}: {key} changed while {mod_key}={locked!r} unchanged — "
            "bump MODULE_LOGIC, per-day diff, owner approval BEFORE re-lock"
        )
    return f"{day}: {key} mismatch"


def _pull_reprice_from_baseline() -> dict[str, tuple[int, int]]:
    """Parse v7 PULL/REPRICE counts from baseline.md table."""
    text_md = BASELINE_PATH.read_text(encoding="utf-8")
    out: dict[str, tuple[int, int]] = {}
    # | 2026-11-18 | 2 | 0 | 15 | 11 |
    for m in re.finditer(
        r"\|\s*(2026-\d{2}-\d{2})\s*\|\s*\d+\s*\|\s*\d+\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|",
        text_md,
    ):
        out[m.group(1)] = (int(m.group(2)), int(m.group(3)))
    return out


def _check_stage_ok(conn: Any, d: date) -> tuple[bool, str]:
    row = get_stage_run(conn, session_date=d, stage="engine")
    if row is None:
        return False, "engine stage_run missing"
    status = str(row.get("status") or "")
    if status != "ok":
        oh = row.get("output_hashes") or {}
        err = oh.get("error") if isinstance(oh, dict) else None
        return False, f"engine status={status}" + (f" error={err}" if err else "")
    return True, "ok"


def _hashes_for_day(conn: Any, d: date, cfg: str) -> dict[str, Any]:
    """Prefer stage_run output_hashes (authoritative post-ok write); else recompute."""
    row = get_stage_run(conn, session_date=d, stage="engine")
    oh = row.get("output_hashes") if row else None
    bevs = [
        dict(r)
        for r in conn.execute(
            text(
                """
                SELECT kind FROM analytics.book_event
                WHERE session_date = :d AND config_hash = :h
                """
            ),
            {"d": d, "h": cfg},
        ).mappings()
    ]
    pull = sum(1 for e in bevs if e.get("kind") == "PULL")
    reprice = sum(1 for e in bevs if e.get("kind") == "REPRICE")
    if isinstance(oh, dict) and oh.get("bars_hash"):
        return {
            "bars_hash": str(oh.get("bars_hash") or ""),
            "metrics_alerts_hash": str(oh.get("metrics_alerts_hash") or ""),
            "book_events_alerts_hash": str(oh.get("book_events_alerts_hash") or ""),
            "pull": pull,
            "reprice": reprice,
        }
    # Fallback recompute (rare: ok status without hashes)
    from undercurrent.engine.run_id import bars_hash as _bars_hash

    bars = load_bars_for_config(conn, session_date=d, config_hash=cfg)
    from datetime import datetime as _dt

    def _norm(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for r in rows:
            dd = {
                k: (v.isoformat() if isinstance(v, _dt) else v) for k, v in dict(r).items()
            }
            if isinstance(dd.get("session_date"), date):
                dd["session_date"] = dd["session_date"].isoformat()
            out.append(dd)
        out.sort(key=lambda r: (str(r["symbol"]), int(r["bar_sec"]), str(r["bar_end"])))
        return out

    mets = [
        dict(r)
        for r in conn.execute(
            text(
                """
                SELECT ts, symbol, name, value, session_date, details, config_hash
                FROM analytics.metric
                WHERE session_date = :d AND config_hash = :h AND name LIKE 'A.%'
                """
            ),
            {"d": d, "h": cfg},
        ).mappings()
    ]
    als = [
        dict(r)
        for r in conn.execute(
            text(
                """
                SELECT ts, session_date, symbol, module, alert_type, severity, explanation,
                       config_hash, ended_at, side, created_at, alert_id, parent_alert_id, run_id
                FROM analytics.alert
                WHERE session_date = :d AND config_hash = :h AND module = 'A'
                """
            ),
            {"d": d, "h": cfg},
        ).mappings()
    ]
    bmets = [
        dict(r)
        for r in conn.execute(
            text(
                """
                SELECT ts, symbol, name, value, session_date, details, config_hash
                FROM analytics.metric
                WHERE session_date = :d AND config_hash = :h AND name LIKE 'B.%'
                """
            ),
            {"d": d, "h": cfg},
        ).mappings()
    ]
    bals = [
        dict(r)
        for r in conn.execute(
            text(
                """
                SELECT ts, session_date, symbol, module, alert_type, severity, explanation,
                       config_hash, ended_at, side, created_at, alert_id, parent_alert_id, run_id
                FROM analytics.alert
                WHERE session_date = :d AND config_hash = :h AND module = 'B'
                """
            ),
            {"d": d, "h": cfg},
        ).mappings()
    ]
    full_events = [
        dict(r)
        for r in conn.execute(
            text(
                """
                SELECT * FROM analytics.book_event
                WHERE session_date = :d AND config_hash = :h
                """
            ),
            {"d": d, "h": cfg},
        ).mappings()
    ]
    return {
        "bars_hash": _bars_hash(_norm(bars)) if bars else "",
        "metrics_alerts_hash": metrics_alerts_hash(mets, als),
        "book_events_alerts_hash": book_events_alerts_hash(full_events, bmets, bals),
        "pull": pull,
        "reprice": reprice,
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--dates",
        nargs="+",
        default=None,
        help="YYYY-MM-DD list (default: all keys in hashes_lock.json)",
    )
    p.add_argument(
        "--run-engine",
        action="store_true",
        help="Run engine REPLAY (non-dry) per date under scripts/heavy.sh before compare",
    )
    args = p.parse_args(argv)
    locks = _load_locks()
    cfg_lock = str(locks.get("config_hash") or "")
    cfg = config_hash(
        Path("configs/analytics.yaml"), Path("configs/market_rules.yaml")
    )
    dates = args.dates or sorted(k for k in locks if re.match(r"\d{4}-\d{2}-\d{2}", k))
    pull_map = _pull_reprice_from_baseline()
    failures: list[str] = []
    failures.extend(_check_module_logic(locks))
    for msg in failures:
        print(f"FAIL {msg}")

    if args.run_engine:
        for ds in dates:
            cmd = [
                str(ROOT / "scripts" / "heavy.sh"),
                "uv",
                "run",
                "python",
                "-m",
                "undercurrent.engine.main",
                "--date",
                ds,
                "--mode",
                "REPLAY",
            ]
            print(f"run-engine {ds}: {' '.join(cmd)}", flush=True)
            proc = subprocess.run(cmd, cwd=str(ROOT), check=False)
            if proc.returncode != 0:
                failures.append(f"{ds}: engine exit={proc.returncode}")
                print(f"Verify: FAIL ({ds} engine exit {proc.returncode})")
                return 1

    eng = make_engine()
    with eng.connect() as conn:
        if cfg_lock and cfg != cfg_lock:
            print(f"WARN config_hash live={cfg[:12]}… lock={cfg_lock[:12]}…")
        for ds in dates:
            d = date.fromisoformat(ds)
            ok, reason = _check_stage_ok(conn, d)
            if not ok:
                failures.append(f"{ds}: stage_run {reason}")
                print(f"{ds}: FAIL stage — {reason}")
                continue
            lock = locks.get(ds)
            if not isinstance(lock, dict):
                failures.append(f"{ds}: missing lock entry")
                continue
            got = _hashes_for_day(conn, d, cfg)
            for key in ("bars_hash", "metrics_alerts_hash", "book_events_alerts_hash"):
                expect = lock.get(key)
                got_v = got.get(key)
                if expect and got_v != expect:
                    reason = _hash_drift_while_logic_unchanged(
                        day=ds, key=key, got=got_v, expect=str(expect), locks=locks
                    ) or f"{ds}: {key} mismatch"
                    failures.append(reason)
                    print(f"{ds}: FAIL {key}")
                    print(f"  got    {got_v}")
                    print(f"  expect {expect}")
                    if "unchanged" in reason:
                        print(f"  gate   {reason}")
            if ds in pull_map:
                ep, er = pull_map[ds]
                if int(got["pull"]) != ep or int(got["reprice"]) != er:
                    failures.append(f"{ds}: PULL/REPRICE mismatch")
                    print(
                        f"{ds}: FAIL PULL/REPRICE got={got['pull']}/{got['reprice']} "
                        f"expect={ep}/{er}"
                    )
            if not any(f.startswith(f"{ds}:") for f in failures):
                print(
                    f"{ds}: OK stage=ok bars={str(got['bars_hash'])[:18]}… "
                    f"PULL={got['pull']} REPRICE={got['reprice']}"
                )

    if failures:
        print("Verify: FAIL")
        for f in failures:
            print(f"  - {f}")
        return 1
    print("Verify: pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
