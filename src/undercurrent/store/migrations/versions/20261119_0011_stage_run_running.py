"""Allow ops.stage_run status running (crash recovery → error).

Revision ID: 20261119_0011
Revises: 20261119_0010
Create Date: 2026-11-19
"""

from __future__ import annotations

from alembic import op

revision = "20261119_0011"
down_revision = "20261119_0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE ops.stage_run DROP CONSTRAINT IF EXISTS stage_run_status_check;
        ALTER TABLE ops.stage_run ADD CONSTRAINT stage_run_status_check
          CHECK (status IN ('ok', 'error', 'skipped', 'running'));
        """
    )
    # Crash recovery: any leftover running rows are failures
    op.execute(
        """
        UPDATE ops.stage_run
        SET status = 'error',
            finished_at = COALESCE(finished_at, now()),
            output_hashes = COALESCE(output_hashes, '{}'::jsonb)
              || jsonb_build_object('error', 'marked_failed_after_crash')
        WHERE status = 'running';
        """
    )


def downgrade() -> None:
    op.execute(
        """
        UPDATE ops.stage_run SET status = 'error' WHERE status = 'running';
        ALTER TABLE ops.stage_run DROP CONSTRAINT IF EXISTS stage_run_status_check;
        ALTER TABLE ops.stage_run ADD CONSTRAINT stage_run_status_check
          CHECK (status IN ('ok', 'error', 'skipped'));
        """
    )
