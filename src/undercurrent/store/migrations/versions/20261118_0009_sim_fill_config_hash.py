"""F007: sim_fill.config_hash for REPLAY replace-per-config (like bars).

Revision ID: 20261118_0009
Revises: 20261117_0008
Create Date: 2026-11-18
"""

from __future__ import annotations

from alembic import op

revision = "20261118_0009"
down_revision = "20261117_0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE exec.sim_fill
            ADD COLUMN IF NOT EXISTS config_hash TEXT NOT NULL DEFAULT '';
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_sim_fill_order_config
            ON exec.sim_fill (order_id, config_hash);
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS exec.ix_sim_fill_order_config;")
    op.execute(
        """
        ALTER TABLE exec.sim_fill
            DROP COLUMN IF EXISTS config_hash;
        """
    )
