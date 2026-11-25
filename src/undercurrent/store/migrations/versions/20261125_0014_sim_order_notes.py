"""Add exec.sim_order.notes for audit annotations (e.g. pre-fix TCA cases).

Revision ID: 20261125_0014
Revises: 20261120_0013
Create Date: 2026-11-25
"""

from __future__ import annotations

from alembic import op

revision = "20261125_0014"
down_revision = "20261120_0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE exec.sim_order
            ADD COLUMN IF NOT EXISTS notes TEXT NULL;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE exec.sim_order
            DROP COLUMN IF EXISTS notes;
        """
    )
