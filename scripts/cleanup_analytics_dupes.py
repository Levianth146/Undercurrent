"""One-time cleanup: keep latest run_id per (session_date, config_hash).

Derived analytics (alert / book_event) — safe to prune. bar/metric already
replace by (session_date, config_hash) without run_id.

Default is dry-run: prints per-table / per-date delete counts. Pass --apply
to delete after review.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from typing import Any

from sqlalchemy import text

from undercurrent.store.db import make_engine

_TABLES: tuple[tuple[str, str], ...] = (
    ("analytics.book_event", "event_id"),
    ("analytics.alert", "alert_id"),
)


def _groups(conn: Any, table: str, pk: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        text(
            f"""
            SELECT session_date, config_hash, run_id, count(*) AS n,
                   max({pk}) AS max_id
            FROM {table}
            WHERE config_hash IS NOT NULL AND run_id IS NOT NULL
            GROUP BY session_date, config_hash, run_id
            ORDER BY session_date, config_hash, max({pk}) DESC
            """
        )
    ).mappings().all()
    return [dict(r) for r in rows]


def plan_deletes(conn: Any) -> dict[str, list[dict[str, Any]]]:
    """Return {table: [{session_date, config_hash, run_id, n, keep: bool}]}."""
    out: dict[str, list[dict[str, Any]]] = {}
    for table, pk in _TABLES:
        groups = _groups(conn, table, pk)
        best: dict[tuple[Any, str], str] = {}
        best_max: dict[tuple[Any, str], int] = {}
        for g in groups:
            key = (g["session_date"], str(g["config_hash"]))
            mid = int(g["max_id"] or 0)
            if key not in best_max or mid > best_max[key]:
                best_max[key] = mid
                best[key] = str(g["run_id"])
        planned: list[dict[str, Any]] = []
        for g in groups:
            key = (g["session_date"], str(g["config_hash"]))
            keep = str(g["run_id"]) == best[key]
            planned.append(
                {
                    "session_date": g["session_date"],
                    "config_hash": g["config_hash"],
                    "run_id": g["run_id"],
                    "n": int(g["n"]),
                    "keep": keep,
                }
            )
        out[table] = planned
    return out


def print_plan(plan: dict[str, list[dict[str, Any]]]) -> None:
    for table, rows in plan.items():
        by_date: dict[str, dict[str, int]] = defaultdict(
            lambda: {"keep": 0, "delete": 0, "runs_del": 0}
        )
        for r in rows:
            d = str(r["session_date"])
            if r["keep"]:
                by_date[d]["keep"] += r["n"]
            else:
                by_date[d]["delete"] += r["n"]
                by_date[d]["runs_del"] += 1
        print(f"\n=== {table} ===")
        print(f"{'date':12} {'keep_rows':>10} {'delete_rows':>12} {'delete_runs':>12}")
        total_del = 0
        for d in sorted(by_date):
            s = by_date[d]
            total_del += s["delete"]
            print(f"{d:12} {s['keep']:10} {s['delete']:12} {s['runs_del']:12}")
        print(f"{'TOTAL delete rows':12} {total_del:10}")


def apply_plan(conn: Any, plan: dict[str, list[dict[str, Any]]]) -> None:
    for table, rows in plan.items():
        for r in rows:
            if r["keep"]:
                continue
            conn.execute(
                text(
                    f"""
                    DELETE FROM {table}
                    WHERE session_date = :d AND config_hash = :h AND run_id = :r
                    """
                ),
                {"d": r["session_date"], "h": r["config_hash"], "r": r["run_id"]},
            )


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="cleanup_analytics_dupes")
    p.add_argument(
        "--apply",
        action="store_true",
        help="Actually DELETE (default: dry-run print only)",
    )
    args = p.parse_args(argv)
    eng = make_engine()
    with eng.connect() as conn:
        plan = plan_deletes(conn)
        print_plan(plan)
        if not args.apply:
            print("\nDry-run only. Re-run with --apply after review.")
            return 0
    with eng.begin() as conn:
        apply_plan(conn, plan)
    print("\nApplied deletes.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
