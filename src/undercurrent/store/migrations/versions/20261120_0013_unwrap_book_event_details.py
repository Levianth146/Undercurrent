"""Unwrap double-encoded analytics.book_event.details jsonb strings.

Revision ID: 20261120_0013
Revises: 20261120_0012
Create Date: 2026-11-20

COPY previously stored json.dumps(...) text as a jsonb *string*. Unwrap to object.
"""

from __future__ import annotations

from alembic import op

revision = "20261120_0013"
down_revision = "20261120_0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Batched-friendly single statement; jsonb string → object when parseable.
    op.execute(
        """
        UPDATE analytics.book_event
           SET details = (details #>> '{}')::jsonb
         WHERE details IS NOT NULL
           AND jsonb_typeof(details) = 'string'
           AND left(details #>> '{}', 1) = '{';
        """
    )


def downgrade() -> None:
    # Irreversible data reshape — leave objects as-is.
    pass
