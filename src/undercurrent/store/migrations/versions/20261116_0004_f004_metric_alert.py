"""F004: analytics.metric/alert config_hash + alert lifecycle columns.

Revision ID: 20261116_0004
Revises: 20261116_0003
Create Date: 2026-11-16

Greenfield installs get the final shape via docs/schema.sql in 0001.
This revision mutates databases that ran an older schema without F004 columns.
"""

from __future__ import annotations

from alembic import op

revision = "20261116_0004"
down_revision = "20261116_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_schema = 'analytics' AND table_name = 'metric'
                  AND column_name = 'config_hash'
            ) THEN
                ALTER TABLE analytics.metric
                    ADD COLUMN config_hash TEXT NOT NULL DEFAULT 'legacy';
                ALTER TABLE analytics.metric DROP CONSTRAINT metric_pkey;
                ALTER TABLE analytics.metric
                    ADD CONSTRAINT metric_pkey
                    PRIMARY KEY (symbol, name, ts, config_hash);
                ALTER TABLE analytics.metric ALTER COLUMN config_hash DROP DEFAULT;
            END IF;
        END $$;
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_metric_session_config
            ON analytics.metric (session_date, config_hash);
        """
    )
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_schema = 'analytics' AND table_name = 'alert'
                  AND column_name = 'config_hash'
            ) THEN
                ALTER TABLE analytics.alert
                    ADD COLUMN config_hash TEXT NOT NULL DEFAULT 'legacy';
                ALTER TABLE analytics.alert
                    DROP CONSTRAINT IF EXISTS alert_run_id_symbol_alert_type_ts_key;
                ALTER TABLE analytics.alert
                    ADD CONSTRAINT alert_run_id_symbol_alert_type_ts_config_hash_key
                    UNIQUE (run_id, symbol, alert_type, ts, config_hash);
                ALTER TABLE analytics.alert ALTER COLUMN config_hash DROP DEFAULT;
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_schema = 'analytics' AND table_name = 'alert'
                  AND column_name = 'ended_at'
            ) THEN
                ALTER TABLE analytics.alert ADD COLUMN ended_at TIMESTAMPTZ;
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_schema = 'analytics' AND table_name = 'alert'
                  AND column_name = 'parent_alert_id'
            ) THEN
                ALTER TABLE analytics.alert
                    ADD COLUMN parent_alert_id BIGINT
                    REFERENCES analytics.alert(alert_id);
            END IF;
        END $$;
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_alert_session_config
            ON analytics.alert (session_date, config_hash);
        """
    )


def downgrade() -> None:
    pass
