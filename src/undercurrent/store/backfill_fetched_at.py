"""Fill ``ref.daily_bar.fetched_at`` from SSI bronze (one-off after migration 0015).

For each row with NULL ``fetched_at``: the newest bronze ``recv_ts`` whose mapped
values equal the stored ones (after column rounding). Writes no other column.
Dry run unless ``--apply``. Rows matching no fetch stay NULL and are reported.

    uv run python -m undercurrent.store.backfill_fetched_at [--apply]
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

from undercurrent.collector.ssi_rebase import RebaseGate, read_markers
from undercurrent.common.settings import get_settings
from undercurrent.store.bronze_reader import iter_bronze_merged
from undercurrent.store.db import make_engine
from undercurrent.store.pipeline import _handle_ssi

_BATCH = 5000
_VALUES = (
    "open_px", "high_px", "low_px", "close_px", "volume", "value_vnd",
    "foreign_buy_val", "foreign_sell_val", "foreign_net_val", "meta",
)
_COLUMNS = ("symbol", "session_date", "provider", *_VALUES, "fetched_at")


@dataclass(frozen=True)
class BackfillReport:
    null_before: int
    filled: int
    older_match: int  # stored values equal an older fetch, not the newest one
    unmatched: int


def _bronze_batches(bronze_root: Path) -> Iterator[list[dict[str, Any]]]:
    batch: list[dict[str, Any]] = []
    days = sorted(p.name for p in bronze_root.iterdir() if (p / "SSI").is_dir())
    gate = RebaseGate(read_markers(bronze_root))
    for day in days:
        for rec in iter_bronze_merged(bronze_root, day, provider="SSI"):
            bars: list[Any] = []
            _handle_ssi(rec, bars, gate)
            for bar in bars:
                row = bar.model_dump()
                row["meta"] = None if row["meta"] is None else json.dumps(row["meta"])
                batch.append(row)
            if len(batch) >= _BATCH:
                yield batch
                batch = []
    if batch:
        yield batch


def _fill(conn: Connection, bronze_root: Path) -> BackfillReport:
    conn.execute(text("CREATE TEMP TABLE ssi_fetch (LIKE ref.daily_bar) ON COMMIT DROP"))
    params = ", ".join(
        "CAST(:meta AS jsonb)" if c == "meta" else f":{c}" for c in _COLUMNS
    )
    insert = text(f"INSERT INTO ssi_fetch ({', '.join(_COLUMNS)}) VALUES ({params})")
    for batch in _bronze_batches(bronze_root):
        conn.execute(insert, batch)
    null_before = int(
        conn.execute(
            text("SELECT count(*) FROM ref.daily_bar WHERE fetched_at IS NULL")
        ).scalar_one()
    )
    stored = ", ".join(f"b.{c}" for c in _VALUES)
    fetched = ", ".join(f"f.{c}" for c in _VALUES)
    rows = conn.execute(
        text(
            f"""
            WITH matched AS (
              SELECT b.symbol, b.session_date, b.provider,
                     max(f.fetched_at) FILTER (
                       WHERE ({stored}) IS NOT DISTINCT FROM ({fetched})
                     ) AS at,
                     max(f.fetched_at) AS newest
              FROM ref.daily_bar b
              JOIN ssi_fetch f USING (symbol, session_date, provider)
              WHERE b.fetched_at IS NULL
              GROUP BY b.symbol, b.session_date, b.provider
            )
            UPDATE ref.daily_bar b SET fetched_at = m.at
            FROM matched m
            WHERE b.symbol = m.symbol AND b.session_date = m.session_date
              AND b.provider = m.provider AND m.at IS NOT NULL
            RETURNING (m.at < m.newest) AS older
            """
        )
    ).fetchall()
    return BackfillReport(
        null_before=null_before,
        filled=len(rows),
        older_match=sum(1 for r in rows if r.older),
        unmatched=null_before - len(rows),
    )


def backfill_fetched_at(engine: Engine, bronze_root: Path, *, apply: bool) -> BackfillReport:
    """One transaction; rolled back unless ``apply``."""
    with engine.connect() as conn:
        tx = conn.begin()
        report = _fill(conn, bronze_root)
        if apply:
            tx.commit()
        else:
            tx.rollback()
    return report


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--bronze-root", default=None)
    p.add_argument("--apply", action="store_true")
    args = p.parse_args(argv)
    root = Path(args.bronze_root or get_settings().bronze_dir)
    report = backfill_fetched_at(make_engine(), root, apply=args.apply)
    print(f"{'applied' if args.apply else 'dry-run'} {report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
