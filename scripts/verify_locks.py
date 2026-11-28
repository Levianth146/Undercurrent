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
6. Live config_hash and hash_scheme equal the lock's (hard FAIL, not a warning)
7. Lock entries and the runs being verified come from full runs (no reused bars,
   no partial --modules)

Every hash mismatch is attributed with the per-day ``inputs`` block:
INPUTS_CHANGED[keys] (inputs differ from the lock), LOGIC_DRIFT (same inputs,
different output), or UNATTRIBUTED (legacy lock entry without inputs).

``--candidate`` prints (never writes) a proposed lock with per-day inputs and
provenance from the current stage_run rows; it refuses reused/partial runs.

Never report pass on leftover table rows while stage_run is error/running.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections.abc import Iterable, Mapping
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import text

from undercurrent.common.settings import get_settings
from undercurrent.common.versions import MODULE_LOGIC_VERSION
from undercurrent.engine.run_id import HASH_SCHEME, bars_hash, config_hash
from undercurrent.ops.fingerprints import ENGINE_INPUT_KEYS, engine_input_block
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


_MODULE_KEYS = (
    ("MODULE_LOGIC_BARS", "bars"),
    ("MODULE_LOGIC_A", "A"),
    ("MODULE_LOGIC_B", "B"),
    ("MODULE_LOGIC_SIM", "sim"),
)
# content hash → (lock key, module) that owns it
_HASH_OWNER = {
    "bars_hash": ("MODULE_LOGIC_BARS", "bars"),
    "metrics_alerts_hash": ("MODULE_LOGIC_A", "A"),
    "book_events_alerts_hash": ("MODULE_LOGIC_B", "B"),
}


def _check_module_logic(locks: dict[str, Any]) -> list[str]:
    """Fail when lock MODULE_LOGIC_* ≠ live MODULE_LOGIC_VERSION."""
    failures: list[str] = []
    for key, mod in _MODULE_KEYS:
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
    owner = _HASH_OWNER.get(key)
    if owner is None:
        return f"{day}: {key} mismatch"
    mod_key, module = owner
    locked = locks.get(mod_key)
    live = MODULE_LOGIC_VERSION.get(module)
    if locked is not None and str(locked) == str(live):
        return (
            f"{day}: {key} changed while {mod_key}={locked!r} unchanged — "
            "bump MODULE_LOGIC, per-day diff, owner approval BEFORE re-lock"
        )
    return f"{day}: {key} mismatch"


FULL_MODULES = "A,B,bars,sim"
_HASH_KEYS = ("bars_hash", "metrics_alerts_hash", "book_events_alerts_hash")


def _check_global(locks: dict[str, Any], *, live_cfg: str) -> list[str]:
    """Hard gates: config_hash and hash_scheme must equal the lock's."""
    fails: list[str] = []
    cfg_lock = str(locks.get("config_hash") or "")
    if cfg_lock and live_cfg != cfg_lock:
        fails.append(
            f"config_hash live={live_cfg[:12]}… lock={cfg_lock[:12]}… "
            "(every bar/B row embeds config_hash — re-lock required, owner approval)"
        )
    lock_scheme = int(locks.get("hash_scheme") or 1)
    if lock_scheme != HASH_SCHEME:
        fails.append(
            f"hash_scheme live={HASH_SCHEME} lock={lock_scheme} "
            "(hashing change, not an output change — re-lock required, owner approval)"
        )
    return fails


def _classify_mismatch(lock_day: dict[str, Any], current_inputs: dict[str, Any]) -> str:
    """Attribute a hash mismatch: INPUTS_CHANGED[keys] | LOGIC_DRIFT | UNATTRIBUTED."""
    locked = lock_day.get("inputs")
    if not isinstance(locked, dict) or not locked:
        return "UNATTRIBUTED"
    changed = [
        k for k in ENGINE_INPUT_KEYS if str(locked.get(k)) != str(current_inputs.get(k))
    ]
    return f"INPUTS_CHANGED[{','.join(changed)}]" if changed else "LOGIC_DRIFT"


def _truthy(v: Any) -> bool:
    return str(v).strip().lower() in {"1", "true", "yes"}


def _provenance_problem(prov: dict[str, Any]) -> str | None:
    """Why a run must not back a lock entry (reused bars / partial modules), else None."""
    if "bar_reuse" not in prov or "modules" not in prov:
        return "unknown provenance (bar_reuse/modules not recorded)"
    if _truthy(prov.get("bar_reuse")):
        return "reused bars (bar_reuse=1)"
    mods = ",".join(sorted(p for p in str(prov.get("modules") or "").split(",") if p))
    if mods != FULL_MODULES:
        return f"partial modules ({mods or 'none'})"
    for k in _HASH_KEYS:
        if str(prov.get(k, "")) == "skipped":
            return f"partial modules ({k}=skipped)"
    return None


def _check_lock_entry_provenance(day: str, entry: dict[str, Any]) -> list[str]:
    prov = entry.get("provenance")
    if not isinstance(prov, dict):
        return []  # legacy entry: covered by UNATTRIBUTED + hash_scheme gate
    why = _provenance_problem(prov)
    return [f"{day}: lock entry comes from a {why} run — not a valid lock"] if why else []


def _candidate_entry(
    *,
    hashes: dict[str, Any],
    inputs: dict[str, Any],
    provenance: dict[str, Any],
) -> tuple[dict[str, Any] | None, str | None]:
    """Proposed lock entry, or (None, reason) when the run cannot back a lock."""
    why = _provenance_problem({**provenance, **hashes})
    if why:
        return None, why
    if "error" in inputs or any(not inputs.get(k) for k in ENGINE_INPUT_KEYS):
        return None, f"incomplete inputs ({inputs.get('error') or 'missing keys'})"
    if any(not hashes.get(k) for k in _HASH_KEYS):
        return None, "missing output hash"
    entry: dict[str, Any] = {k: hashes[k] for k in _HASH_KEYS}
    entry["inputs"] = {k: inputs[k] for k in ENGINE_INPUT_KEYS}
    entry["provenance"] = {
        "run_id": provenance.get("run_id"),
        "bar_reuse": False,
        "modules": FULL_MODULES,
        "hash_scheme": HASH_SCHEME,
    }
    return entry, None


def _stage_oh(conn: Any, d: date) -> dict[str, Any]:
    row = get_stage_run(conn, session_date=d, stage="engine")
    oh = row.get("output_hashes") if row else None
    if isinstance(oh, str):
        oh = json.loads(oh)
    return dict(oh) if isinstance(oh, dict) else {}


def _current_provenance(conn: Any, d: date, oh: dict[str, Any]) -> dict[str, Any]:
    """Provenance of the run behind stage_run; legacy rows → its ENGINE_RUN audit row."""
    prov: dict[str, Any] = {"run_id": oh.get("run_id")}
    if "bar_reuse" in oh and "modules" in oh:
        prov.update(bar_reuse=oh["bar_reuse"], modules=oh["modules"], source="stage_run")
        return prov
    row = conn.execute(
        text(
            """
            SELECT after_state FROM ops.audit_log
            WHERE action = 'ENGINE_RUN' AND after_state->>'session_date' = :d
              AND after_state->>'bars_hash' = :bh
            ORDER BY ts DESC LIMIT 1
            """
        ),
        {"d": d.isoformat(), "bh": str(oh.get("bars_hash") or "")},
    ).first()
    if row is None:
        return prov
    a = row[0] if isinstance(row[0], dict) else json.loads(row[0])
    partial = any(str(a.get(k)) == "skipped" for k in _HASH_KEYS)
    prov.update(
        bar_reuse=bool(a.get("bar_reuse")),
        # The cycle never passes --modules; A/B hashes "skipped" ⇒ partial run.
        modules="A,bars" if partial else FULL_MODULES,
        source="audit_log",
    )
    return prov


def _current_inputs(
    conn: Any, d: date, oh: dict[str, Any], *, bronze_root: Path
) -> dict[str, Any]:
    inp = oh.get("inputs")
    if isinstance(inp, dict) and inp and "error" not in inp:
        return dict(inp)
    # Legacy stage_run (pre input block): recompute σ/ADV + ledger digests now.
    return engine_input_block(
        conn,
        session_date=d,
        bronze_root=bronze_root,
        bronze_neo_fp=str(oh.get("bronze_neo_fp") or ""),
        config_hash=str(oh.get("config_hash") or ""),
    )


def _bars_hash_current_scheme(conn: Any, d: date, cfg: str, oh: dict[str, Any]) -> str | None:
    """stage_run bars_hash if written under the live scheme, else recompute from DB.

    Scheme 2 is path-independent, so the DB rows hash exactly like the fresh build.
    """
    if str(oh.get("hash_scheme") or "1") == str(HASH_SCHEME) and oh.get("bars_hash"):
        return str(oh["bars_hash"])
    rows = load_bars_for_config(conn, session_date=d, config_hash=cfg)
    return bars_hash(rows) if rows else None


_TCA_KEY = re.compile(r"^tca_order_(\d+)$")


def _tca_order_ids(locks: dict[str, Any]) -> list[int]:
    return sorted(int(m.group(1)) for k in locks if (m := _TCA_KEY.match(k)))


def _load_tca(conn: Any, order_ids: list[int]) -> dict[int, dict[str, Any] | None]:
    """Current TCA hash + the sim logic that produced it (tca.meta) per order."""
    out: dict[int, dict[str, Any] | None] = {}
    for oid in order_ids:
        row = conn.execute(
            text(
                "SELECT tca->>'tca_hash' AS h, tca->'meta'->>'sim_logic' AS sl "
                "FROM exec.sim_order WHERE order_id = :o"
            ),
            {"o": oid},
        ).first()
        out[oid] = (
            None if row is None or row[0] is None else {"tca_hash": row[0], "sim_logic": row[1]}
        )
    return out


def _tca_failures(
    locks: dict[str, Any], current: dict[int, dict[str, Any] | None], *, live_sim: str
) -> list[str]:
    """tca_order_* gate: hash match, produced by the live sim logic, drift attribution."""
    fails: list[str] = []
    locked_sim = locks.get("MODULE_LOGIC_SIM")
    for oid in _tca_order_ids(locks):
        key = f"tca_order_{oid}"
        expect = str(locks[key])
        cur = current.get(oid)
        if cur is None:
            fails.append(f"{key}: TCA missing in exec.sim_order")
            continue
        if cur.get("sim_logic") != live_sim:
            fails.append(
                f"{key}: TCA not produced by live sim logic "
                f"(meta={cur.get('sim_logic')!r}, live={live_sim!r}) — re-run the engine"
            )
            continue
        if str(cur.get("tca_hash")) != expect:
            if locked_sim is not None and str(locked_sim) == live_sim:
                fails.append(
                    f"{key}: changed while MODULE_LOGIC_SIM={live_sim!r} unchanged — "
                    "bump MODULE_LOGIC, per-order diff, owner approval BEFORE re-lock"
                )
            else:
                fails.append(f"{key}: mismatch (got {str(cur.get('tca_hash'))[:12]}…)")
    return fails


def _candidate_tca(
    locks: dict[str, Any], current: dict[int, dict[str, Any] | None], *, live_sim: str
) -> tuple[dict[str, Any], list[str]]:
    """Proposed tca_order_* from TCA rows written under the live sim logic only."""
    out: dict[str, Any] = {"MODULE_LOGIC_SIM": live_sim}
    refused: list[str] = []
    for oid in _tca_order_ids(locks):
        cur = current.get(oid)
        if cur is None or cur.get("sim_logic") != live_sim:
            got = None if cur is None else cur.get("sim_logic")
            refused.append(f"tca_order_{oid}: not produced by live sim logic (meta={got!r})")
            continue
        out[f"tca_order_{oid}"] = cur["tca_hash"]
    return out, refused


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


_HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def _engine_representation(rows: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Stored rows as the engine hashed them. The content hash covers the text of each
    value, and the DB returns the same data in other forms: UTC timestamps (engine
    +07:00), Decimal book prices (engine float), metric ``details`` as JSON text."""
    out: list[dict[str, Any]] = []
    for row in rows:
        conv: dict[str, Any] = {}
        for key, value in row.items():
            if isinstance(value, datetime):
                value = value.astimezone(_HCM)
            elif isinstance(value, Decimal):
                value = float(value)
            elif key == "details" and isinstance(value, str):
                value = json.loads(value)
            conv[key] = value
        out.append(conv)
    return out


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
                ORDER BY event_id
                """
            ),
            {"d": d, "h": cfg},
        ).mappings()
    ]
    return {
        "bars_hash": _bars_hash(_norm(bars)) if bars else "",
        "metrics_alerts_hash": metrics_alerts_hash(
            _engine_representation(mets), _engine_representation(als)
        ),
        "book_events_alerts_hash": book_events_alerts_hash(
            _engine_representation(full_events),
            _engine_representation(bmets),
            _engine_representation(bals),
        ),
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
    p.add_argument(
        "--candidate",
        action="store_true",
        help="Print (never write) a proposed lock from current stage_run rows",
    )
    args = p.parse_args(argv)
    locks = _load_locks()
    cfg = config_hash(
        Path("configs/analytics.yaml"), Path("configs/market_rules.yaml")
    )
    dates = args.dates or sorted(k for k in locks if re.match(r"\d{4}-\d{2}-\d{2}", k))
    if args.candidate:
        return _print_candidate(dates, cfg)
    pull_map = _pull_reprice_from_baseline()
    failures: list[str] = []
    failures.extend(_check_module_logic(locks))
    failures.extend(_check_global(locks, live_cfg=cfg))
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

    bronze_root = Path(get_settings().bronze_dir)
    eng = make_engine()
    with eng.connect() as conn:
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
            for msg in _check_lock_entry_provenance(ds, lock):
                failures.append(msg)
                print(f"{ds}: FAIL {msg}")
            oh = _stage_oh(conn, d)
            prov = _current_provenance(conn, d, oh)
            why = _provenance_problem({**prov, **oh})
            if why:
                failures.append(f"{ds}: current engine run is {why} — cannot verify")
                print(f"{ds}: FAIL current run {why}")
            got = _hashes_for_day(conn, d, cfg)
            got["bars_hash"] = _bars_hash_current_scheme(conn, d, cfg, oh) or got["bars_hash"]
            cur_inputs: dict[str, Any] | None = None
            for key in _HASH_KEYS:
                expect = lock.get(key)
                got_v = got.get(key)
                if expect and got_v != expect:
                    if cur_inputs is None:
                        cur_inputs = _current_inputs(conn, d, oh, bronze_root=bronze_root)
                    cls = _classify_mismatch(lock, cur_inputs)
                    gate = _hash_drift_while_logic_unchanged(
                        day=ds, key=key, got=got_v, expect=str(expect), locks=locks
                    )
                    if cls == "LOGIC_DRIFT" and gate:
                        reason = f"{gate} [LOGIC_DRIFT]"
                    else:
                        reason = f"{ds}: {key} mismatch [{cls}]"
                    failures.append(reason)
                    print(f"{ds}: FAIL {key} [{cls}]")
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

    with eng.connect() as conn:
        tca_cur = _load_tca(conn, _tca_order_ids(locks))
    live_sim = str(MODULE_LOGIC_VERSION.get("sim"))
    for msg in _tca_failures(locks, tca_cur, live_sim=live_sim):
        failures.append(msg)
        print(f"FAIL {msg}")
    for oid, cur in tca_cur.items():
        if cur and str(cur.get("tca_hash")) == str(locks.get(f"tca_order_{oid}")):
            print(f"tca_order_{oid}: OK {str(cur['tca_hash'])[:12]}…")

    if failures:
        print("Verify: FAIL")
        for f in failures:
            print(f"  - {f}")
        return 1
    print("Verify: pass")
    return 0


def _print_candidate(dates: list[str], cfg: str) -> int:
    """Print a proposed lock (stdout JSON). Never writes docs/locks."""
    bronze_root = Path(get_settings().bronze_dir)
    cand: dict[str, Any] = {
        "config_hash": cfg,
        "hash_scheme": HASH_SCHEME,
        "MODULE_LOGIC_BARS": MODULE_LOGIC_VERSION.get("bars"),
        "MODULE_LOGIC_A": MODULE_LOGIC_VERSION.get("A"),
        "MODULE_LOGIC_B": MODULE_LOGIC_VERSION.get("B"),
    }
    refused: list[str] = []
    eng = make_engine()
    with eng.connect() as conn:
        for ds in dates:
            d = date.fromisoformat(ds)
            ok, reason = _check_stage_ok(conn, d)
            if not ok:
                refused.append(f"{ds}: stage_run {reason}")
                continue
            oh = _stage_oh(conn, d)
            if str(oh.get("config_hash") or cfg) != cfg:
                refused.append(f"{ds}: stage_run config_hash ≠ live config")
                continue
            hashes = {
                "bars_hash": _bars_hash_current_scheme(conn, d, cfg, oh),
                "metrics_alerts_hash": oh.get("metrics_alerts_hash"),
                "book_events_alerts_hash": oh.get("book_events_alerts_hash"),
            }
            entry, why = _candidate_entry(
                hashes=hashes,
                inputs=_current_inputs(conn, d, oh, bronze_root=bronze_root),
                provenance=_current_provenance(conn, d, oh),
            )
            if entry is None:
                refused.append(f"{ds}: {why}")
            else:
                cand[ds] = entry
        tca_cand, tca_refused = _candidate_tca(
            _load_locks(),
            _load_tca(conn, _tca_order_ids(_load_locks())),
            live_sim=str(MODULE_LOGIC_VERSION.get("sim")),
        )
    cand.update(tca_cand)
    refused.extend(tca_refused)
    print(json.dumps(cand, indent=2))
    for r in refused:
        print(f"REFUSED {r}", file=sys.stderr)
    return 1 if refused else 0


if __name__ == "__main__":
    raise SystemExit(main())
