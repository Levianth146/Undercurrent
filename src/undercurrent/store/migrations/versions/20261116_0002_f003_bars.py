"""F003: analytics.bar config_hash + OI; ops.dq_issue source + aggregate unique.

Revision ID: 20261116_0002
Revises: 20261116_0001
Create Date: 2026-11-16

Greenfield installs already apply the final shape via docs/schema.sql in 0001.
This revision only mutates databases that ran an older 0001 without F003 columns.
"""

from __future__ import annotations

from alembic import op

revision = "20261116_0002"
down_revision = "20261116_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_schema = 'analytics' AND table_name = 'bar'
                  AND column_name = 'config_hash'
            ) THEN
                ALTER TABLE analytics.bar ADD COLUMN config_hash TEXT NOT NULL DEFAULT 'legacy';
                ALTER TABLE analytics.bar ADD COLUMN open_interest BIGINT;
                ALTER TABLE analytics.bar DROP CONSTRAINT bar_pkey;
                ALTER TABLE analytics.bar
                    ADD CONSTRAINT bar_pkey
                    PRIMARY KEY (symbol, bar_sec, bar_end, config_hash);
                ALTER TABLE analytics.bar ALTER COLUMN config_hash DROP DEFAULT;
            ELSIF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_schema = 'analytics' AND table_name = 'bar'
                  AND column_name = 'open_interest'
            ) THEN
                ALTER TABLE analytics.bar ADD COLUMN open_interest BIGINT;
            END IF;
        END $$;
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_bar_session_config
            ON analytics.bar (session_date, config_hash);
        CREATE INDEX IF NOT EXISTS ix_bar_symbol_slot
            ON analytics.bar (symbol, session_date, slot, bar_sec);
        """
    )
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_schema = 'ops' AND table_name = 'dq_issue'
                  AND column_name = 'source'
            ) THEN
                ALTER TABLE ops.dq_issue
                    ADD COLUMN source TEXT NOT NULL DEFAULT 'pipeline';
            END IF;
        END $$;
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS uq_dq_issue_aggregate
            ON ops.dq_issue (session_date, issue_type, COALESCE(symbol, ''), source)
            WHERE source = 'aggregate';
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_dq_issue_aggregate")
    op.execute("ALTER TABLE ops.dq_issue DROP COLUMN IF EXISTS source")
    op.execute("DROP INDEX IF EXISTS ix_bar_symbol_slot")
    op.execute("DROP INDEX IF EXISTS ix_bar_session_config")
