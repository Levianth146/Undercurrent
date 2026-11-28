"""Add ref.daily_bar.fetched_at (provider fetch time; guards against older re-ingest).

Nullable, no default: existing rows are filled from bronze by
scripts/backfill_daily_bar_fetched_at.py.

Revision ID: 20261128_0015
Revises: 20261125_0014
Create Date: 2026-11-28
"""

from __future__ import annotations

from alembic import op

revision = "20261128_0015"
down_revision = "20261125_0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE ref.daily_bar
            ADD COLUMN IF NOT EXISTS fetched_at TIMESTAMPTZ NULL;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE ref.daily_bar
            DROP COLUMN IF EXISTS fetched_at;
        """
    )
