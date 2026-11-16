"""Add deriv.future_snapshot.cum_val for futures bar value.

Revision ID: 20261116_0003
Revises: 20261116_0002
Create Date: 2026-11-16
"""

from __future__ import annotations

from alembic import op

revision = "20261116_0003"
down_revision = "20261116_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE deriv.future_snapshot
            ADD COLUMN IF NOT EXISTS cum_val NUMERIC(22,2);
        """
    )


def downgrade() -> None:
    op.execute("ALTER TABLE deriv.future_snapshot DROP COLUMN IF EXISTS cum_val")
