"""F005: book_event partition columns + alert.side UNIQUE.

Revision ID: 20261116_0007
Revises: 20261116_0006
Create Date: 2026-11-16

Greenfield installs get the final shape via docs/schema.sql in 0001.
This revision mutates databases that ran an older schema without F005 columns.
"""

from __future__ import annotations

from alembic import op

revision = "20261116_0007"
down_revision = "20261116_0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_schema = 'analytics' AND table_name = 'book_event'
                  AND column_name = 'session_date'
            ) THEN
                ALTER TABLE analytics.book_event
                    ADD COLUMN session_date DATE,
                    ADD COLUMN config_hash TEXT,
                    ADD COLUMN run_id TEXT;
                UPDATE analytics.book_event
                   SET session_date = (ts AT TIME ZONE 'Asia/Ho_Chi_Minh')::date,
                       config_hash = COALESCE(config_hash, 'legacy'),
                       run_id = COALESCE(run_id, 'legacy')
                 WHERE session_date IS NULL;
                ALTER TABLE analytics.book_event
                    ALTER COLUMN session_date SET NOT NULL,
                    ALTER COLUMN config_hash SET NOT NULL,
                    ALTER COLUMN run_id SET NOT NULL;
            END IF;
        END $$;
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_book_event_session_config
            ON analytics.book_event (session_date, config_hash, run_id);
        """
    )
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_schema = 'analytics' AND table_name = 'alert'
                  AND column_name = 'side'
            ) THEN
                ALTER TABLE analytics.alert
                    ADD COLUMN side TEXT
                    CHECK (side IS NULL OR side IN ('BID','ASK'));
            END IF;
        END $$;
        """
    )
    op.execute(
        """
        DO $$
        BEGIN
            -- Drop legacy unique without side (name varies by install)
            ALTER TABLE analytics.alert
                DROP CONSTRAINT IF EXISTS alert_run_id_symbol_alert_type_ts_key;
            ALTER TABLE analytics.alert
                DROP CONSTRAINT IF EXISTS alert_run_id_symbol_alert_type_ts_config_hash_key;
            ALTER TABLE analytics.alert
                DROP CONSTRAINT IF EXISTS alert_run_id_symbol_alert_type_side_ts_config_hash_key;
            ALTER TABLE analytics.alert
                ADD CONSTRAINT alert_run_id_symbol_alert_type_side_ts_config_hash_key
                UNIQUE NULLS NOT DISTINCT (run_id, symbol, alert_type, side, ts, config_hash);
        END $$;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE analytics.alert
            DROP CONSTRAINT IF EXISTS alert_run_id_symbol_alert_type_side_ts_config_hash_key;
        ALTER TABLE analytics.alert
            ADD CONSTRAINT alert_run_id_symbol_alert_type_ts_config_hash_key
            UNIQUE (run_id, symbol, alert_type, ts, config_hash);
        ALTER TABLE analytics.alert DROP COLUMN IF EXISTS side;
        DROP INDEX IF EXISTS analytics.ix_book_event_session_config;
        ALTER TABLE analytics.book_event
            DROP COLUMN IF EXISTS session_date,
            DROP COLUMN IF EXISTS config_hash,
            DROP COLUMN IF EXISTS run_id;
        """
    )
