"""F007: sim_order research_mode / gate_overall / reserve columns.

Revision ID: 20261117_0008
Revises: 20261116_0007
Create Date: 2026-11-17
"""

from __future__ import annotations

from alembic import op

revision = "20261117_0008"
down_revision = "20261116_0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE exec.sim_order
            ADD COLUMN IF NOT EXISTS research_mode BOOLEAN NOT NULL DEFAULT FALSE,
            ADD COLUMN IF NOT EXISTS gate_overall TEXT NULL,
            ADD COLUMN IF NOT EXISTS reserve_cash_vnd NUMERIC(22,2) NULL,
            ADD COLUMN IF NOT EXISTS reserve_qty BIGINT NULL;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE exec.sim_order
            DROP COLUMN IF EXISTS research_mode,
            DROP COLUMN IF EXISTS gate_overall,
            DROP COLUMN IF EXISTS reserve_cash_vnd,
            DROP COLUMN IF EXISTS reserve_qty;
        """
    )
