"""ops.stage_run for incremental daily cycle fingerprints.

Revision ID: 20261119_0010
Revises: 20261118_0009
Create Date: 2026-11-19
"""

from __future__ import annotations

from alembic import op

revision = "20261119_0010"
down_revision = "20261118_0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS ops.stage_run (
            session_date DATE NOT NULL,
            stage TEXT NOT NULL CHECK (stage IN ('ssi', 'ingest', 'engine')),
            input_fingerprint TEXT NOT NULL,
            output_hashes JSONB NOT NULL DEFAULT '{}'::jsonb,
            status TEXT NOT NULL CHECK (status IN ('ok', 'error', 'skipped')),
            started_at TIMESTAMPTZ NOT NULL,
            finished_at TIMESTAMPTZ,
            PRIMARY KEY (session_date, stage)
        );
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS ops.stage_run;")
