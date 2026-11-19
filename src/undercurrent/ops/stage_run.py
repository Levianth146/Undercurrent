"""ops.stage_run upsert / lookup."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection


def get_stage_run(
    conn: Connection, *, session_date: date, stage: str
) -> dict[str, Any] | None:
    row = conn.execute(
        text(
            """
            SELECT session_date, stage, input_fingerprint, output_hashes,
                   status, started_at, finished_at
            FROM ops.stage_run
            WHERE session_date = :d AND stage = :s
            """
        ),
        {"d": session_date, "s": stage},
    ).mappings().first()
    return dict(row) if row else None


def upsert_stage_run(
    conn: Connection,
    *,
    session_date: date,
    stage: str,
    input_fingerprint: str,
    output_hashes: dict[str, Any],
    status: str,
    started_at: datetime,
    finished_at: datetime | None,
) -> None:
    conn.execute(
        text(
            """
            INSERT INTO ops.stage_run (
              session_date, stage, input_fingerprint, output_hashes,
              status, started_at, finished_at
            ) VALUES (
              :d, :s, :fp, CAST(:oh AS jsonb), :st, :sa, :fa
            )
            ON CONFLICT (session_date, stage) DO UPDATE SET
              input_fingerprint = EXCLUDED.input_fingerprint,
              output_hashes = EXCLUDED.output_hashes,
              status = EXCLUDED.status,
              started_at = EXCLUDED.started_at,
              finished_at = EXCLUDED.finished_at
            """
        ),
        {
            "d": session_date,
            "s": stage,
            "fp": input_fingerprint,
            "oh": __import__("json").dumps(output_hashes),
            "st": status,
            "sa": started_at,
            "fa": finished_at,
        },
    )


def mark_engine_dirty_from(
    conn: Connection, *, from_date: date, to_date: date | None = None
) -> None:
    """Invalidate engine stage_run rows on/after from_date (fingerprint mismatch next cycle).

    Optional ``to_date`` caps the range (inclusive) so a deep SSI backfill does not
    dirty sessions whose ADV20/σ window cannot include the changed bar.
    """
    if to_date is None:
        conn.execute(
            text(
                """
                UPDATE ops.stage_run
                SET input_fingerprint = 'DIRTY:' || input_fingerprint,
                    status = 'skipped'
                WHERE stage = 'engine' AND session_date >= :d
                  AND input_fingerprint NOT LIKE 'DIRTY:%'
                """
            ),
            {"d": from_date},
        )
        return
    conn.execute(
        text(
            """
            UPDATE ops.stage_run
            SET input_fingerprint = 'DIRTY:' || input_fingerprint,
                status = 'skipped'
            WHERE stage = 'engine'
              AND session_date >= :d
              AND session_date <= :t
              AND input_fingerprint NOT LIKE 'DIRTY:%'
            """
        ),
        {"d": from_date, "t": to_date},
    )


def fail_running_stage_runs(conn: Connection) -> int:
    """Mark leftover status=running rows as error (post-crash recovery)."""
    res = conn.execute(
        text(
            """
            UPDATE ops.stage_run
            SET status = 'error',
                finished_at = COALESCE(finished_at, now()),
                output_hashes = COALESCE(output_hashes, '{}'::jsonb)
                  || jsonb_build_object('error', 'marked_failed_after_crash')
            WHERE status = 'running'
            """
        )
    )
    return int(res.rowcount or 0)
