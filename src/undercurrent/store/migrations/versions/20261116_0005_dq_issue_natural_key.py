"""F002 close-out: ops.dq_issue natural unique key (all sources).

Revision ID: 20261116_0005
Revises: 20261116_0004
Create Date: 2026-11-16

Replaces partial uq_dq_issue_aggregate (source='aggregate' only) with a full
unique index on (session_date, issue_type, coalesce(symbol,''), source) so
re-ingest upserts replace count/details instead of appending rows.
"""

from __future__ import annotations

from alembic import op

revision = "20261116_0005"
down_revision = "20261116_0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Keep the newest row per natural key before enforcing uniqueness.
    op.execute(
        """
        DELETE FROM ops.dq_issue a
        USING ops.dq_issue b
        WHERE a.session_date IS NOT DISTINCT FROM b.session_date
          AND a.issue_type = b.issue_type
          AND COALESCE(a.symbol, '') = COALESCE(b.symbol, '')
          AND a.source = b.source
          AND a.issue_id < b.issue_id
        """
    )
    op.execute("DROP INDEX IF EXISTS ops.uq_dq_issue_aggregate")
    op.execute("DROP INDEX IF EXISTS uq_dq_issue_aggregate")
    op.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS uq_dq_issue_natural
            ON ops.dq_issue (session_date, issue_type, COALESCE(symbol, ''), source)
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ops.uq_dq_issue_natural")
    op.execute("DROP INDEX IF EXISTS uq_dq_issue_natural")
    op.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS uq_dq_issue_aggregate
            ON ops.dq_issue (session_date, issue_type, COALESCE(symbol, ''), source)
            WHERE source = 'aggregate'
        """
    )
