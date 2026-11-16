"""F002: ops.dq_issue.session_date NOT NULL + NULLS NOT DISTINCT unique.

Revision ID: 20261116_0006
Revises: 20261116_0005
Create Date: 2026-11-16

PHASE_MISMATCH rows previously had session_date NULL; NULLS are distinct in a
plain unique index, so re-ingest appended rows. Delete orphans, enforce NOT NULL,
and recreate the natural-key index with NULLS NOT DISTINCT (PG16).
"""

from __future__ import annotations

from alembic import op

revision = "20261116_0006"
down_revision = "20261116_0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("DELETE FROM ops.dq_issue WHERE session_date IS NULL")
    op.execute("DROP INDEX IF EXISTS ops.uq_dq_issue_natural")
    op.execute("DROP INDEX IF EXISTS uq_dq_issue_natural")
    op.execute("ALTER TABLE ops.dq_issue ALTER COLUMN session_date SET NOT NULL")
    op.execute(
        """
        CREATE UNIQUE INDEX uq_dq_issue_natural
            ON ops.dq_issue (session_date, issue_type, symbol, source)
            NULLS NOT DISTINCT
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ops.uq_dq_issue_natural")
    op.execute("DROP INDEX IF EXISTS uq_dq_issue_natural")
    op.execute("ALTER TABLE ops.dq_issue ALTER COLUMN session_date DROP NOT NULL")
    op.execute(
        """
        CREATE UNIQUE INDEX uq_dq_issue_natural
            ON ops.dq_issue (session_date, issue_type, COALESCE(symbol, ''), source)
        """
    )
