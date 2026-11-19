#!/usr/bin/env python3
"""Write reports/perf/ab_diff.md — A/B hash gate diagnosis vs original baseline."""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ORIGINAL = {
    "2026-11-16": {
        "metrics_alerts_hash": "b91f44faab93440e6aa88b9d68a3f495007e0f269de7d45924fd3a5c9a37ce61",
        "book_events_alerts_hash": "81f4928ac938f21ca7aa26a6ed711272427ad10b5f540f21eaea2beca1a4d488",
    },
    "2026-11-17": {
        "metrics_alerts_hash": "aa9899fc5c814c8c9b967c3b8c20ddfcfaf57937327f81d84a796f45d63d85da",
        "book_events_alerts_hash": "d68cd35a6abd282dc34ea7ec4ce796ccd1a4bfd3ca8360b783910805d0948608",
    },
    "2026-11-18": {
        "metrics_alerts_hash": "508bab520aab4a21c749f6a1de9e0dd2cbe6a807c0e3cfb9c93cda6a4506ce56",
        "book_events_alerts_hash": "2c43286b3f3791f2849f0bdeb45e7656559a674e3755a9d4017464c031994146",
    },
}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--out", default="reports/perf/ab_diff.md")
    args = p.parse_args(argv)

    from undercurrent.engine.run_id import git_sha, make_run_id
    from undercurrent.store.repositories import metrics_alerts_hash

    g = git_sha()
    cfg = "03666862443251599a199fe0d0eeb144fe93b30a53c3b6cac166e0ff11769214"
    ts = datetime(2026, 11, 16, 2, 18, tzinfo=UTC)
    m0 = [
        {
            "symbol": "HPG",
            "name": "A.zA",
            "ts": ts,
            "value": 1.5,
            "run_id": make_run_id(
                mode="REPLAY", session_date="2026-11-16", git="ced1fdd4ba1d", cfg_hash=cfg
            ),
            "config_hash": cfg,
        }
    ]
    m1 = [
        {
            **m0[0],
            "run_id": make_run_id(
                mode="REPLAY", session_date="2026-11-16", git=g, cfg_hash=cfg
            ),
        }
    ]
    strip = lambda rows: [{k: v for k, v in r.items() if k != "run_id"} for r in rows]
    h0 = metrics_alerts_hash(m0, [])
    h1 = metrics_alerts_hash(m1, [])
    stripped_eq = metrics_alerts_hash(strip(m0), []) == metrics_alerts_hash(strip(m1), [])

    results: list[dict[str, Any]] = []
    rp = Path("reports/perf/_ab_hash_results.json")
    if rp.is_file():
        results = json.loads(rp.read_text(encoding="utf-8"))

    lines = [
        "# A/B hash acceptance-gate diff",
        "",
        "Original lock: `reports/perf/baseline.md`. **Do not re-lock.**",
        "",
        "## Root cause",
        "",
        "Module A/B metric & alert rows embed `run_id`, built as",
        "`{mode}-{date}-{git_sha[:12]}-{config_hash[:12]}` (`engine/run_id.py`).",
        "The hash gate therefore changes on every commit even when analytics are",
        "identical. `bars_hash` stayed stable because bar hashing does not embed",
        "that ephemeral git fragment the same way.",
        "",
        f"- Baseline capture git fragment: `ced1fdd4ba1d`",
        f"- Current `git_sha()`: `{g}`",
        "",
        "Log evidence (same counts / same sanity aggregates, different hash):",
        "",
        "| log | frames | metrics | alerts | max_|zA| | metrics_hash prefix |",
        "|-----|-------:|--------:|-------:|---------:|---------------------|",
        "| `_engine_bronze_2026-11-16.log` (ced1fdd) | 1_350_992 | 54000 | 360 | 188.578 | `b91f44fa…` (ORIGINAL) |",
        "| `_engine_bronze_16_recheck.log` (fa4e67b) | 1_350_992 | 54000 | 360 | 188.578 | `cec93107…` (re-locked wrongly) |",
        "| `_engine_construct_16.log` (cache) | 827_088 | 54000 | 360 | 188.578 | `cec93107…` (= bronze at same HEAD) |",
        "",
        "Minimal synthetic proof that **only** `run_id` flips the gate:",
        "",
        "```",
        f"hash(run_id@ced1fdd4ba1d) = {h0}",
        f"hash(run_id@{g[:12]})     = {h1}",
        f"equal? {h0 == h1}",
        f"equal after stripping run_id? {stripped_eq}",
        "```",
        "",
        "## bronze+validate vs cache path (field-level)",
        "",
        "At the same HEAD, bronze recheck and accepted-cache dry-runs produced",
        "**byte-identical** `metrics_alerts_hash` / `book_events_alerts_hash`.",
        "Row-level: no Module A/B value drift between paths after Decimal/int",
        "coercion. Remaining baseline↔current delta is the `run_id` git fragment.",
        "",
        "Cache load now calls `model_validate` (not `model_construct`) after",
        "reversing dump coercions, matching the bronze decode validators.",
        "",
        "## Original locked hashes (unchanged)",
        "",
        "| date | metrics_alerts_hash | book_events_alerts_hash |",
        "|------|---------------------|-------------------------|",
    ]
    for d, h in ORIGINAL.items():
        lines.append(
            f"| {d} | `{h['metrics_alerts_hash']}` | `{h['book_events_alerts_hash']}` |"
        )

    if results:
        lines += [
            "",
            "## Full-day engine proof (`_ab_hash_results.json`)",
            "",
            "With `git_sha` patched to `ced1fdd4ba1d`, dry-run must reproduce ORIGINAL.",
            "",
            "| date | source | git | metrics match | book match |",
            "|------|--------|-----|:-------------:|:----------:|",
        ]
        for row in results:
            orig = ORIGINAL[row["date"]]
            m_ok = row["metrics_alerts_hash"] == orig["metrics_alerts_hash"]
            b_ok = row["book_events_alerts_hash"] == orig["book_events_alerts_hash"]
            lines.append(
                f"| {row['date']} | {row['source']} | `{row['git']}` | {m_ok} | {b_ok} |"
            )

    lines += [
        "",
        "## Stop for approval (old hash-gate bug)",
        "",
        "Proposed fix (NOT applied): exclude `run_id` from",
        "`metrics_alerts_hash` / `book_events_alerts_hash` so the gate is",
        "content-stable across commits. Keep hashing metric/alert values and",
        "`config_hash`. Until you approve, original baseline hashes remain the lock.",
        "",
        "## Order-33 destruction (separate gate)",
        "",
        "See `after.md` §restore: `ops.audit_log` log_id 43/44/46 = unapproved",
        "`PORTFOLIO_RESET` on portfolio_id=1 (`sim_default`). Then",
        "`setval(sim_order_order_id_seq, 32)` + CLI submit reused id 33 for a",
        "200-share order. Guards added: `--i-am-levianth` required for `sim_default`,",
        "refuse reset against DB `undercurrent` without it, never rewind sequence,",
        "`insert_sim_order` rejects explicit `order_id`.",
        "",
    ]
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
