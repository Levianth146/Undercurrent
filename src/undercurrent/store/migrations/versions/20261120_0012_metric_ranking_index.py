"""Index for foreign ranking DISTINCT ON (symbol, name) … ts DESC.

Revision ID: 20261120_0012
Revises: 20261119_0011
Create Date: 2026-11-20
"""

from __future__ import annotations

from alembic import op

revision = "20261120_0012"
down_revision = "20261119_0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_metric_ranking_slot
          ON analytics.metric (session_date, config_hash, name, symbol, ts DESC)
          WHERE name IN ('A.cusum_pos', 'A.cusum_neg', 'A.z');
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS analytics.ix_metric_ranking_slot;")
