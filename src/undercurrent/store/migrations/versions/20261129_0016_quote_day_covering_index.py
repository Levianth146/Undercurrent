"""Covering index on mkt.quote_snapshot for the /v1/dq/{date} day queries.

The hypertable is partitioned on exchange_ts, so a session_date filter cannot exclude
chunks and each day query read every chunk. With this index the three queries are
index-only: other days cost one index probe, and rows arrive ordered by symbol.
Read path only: no rows change.

Revision ID: 20261129_0016
Revises: 20261128_0015
Create Date: 2026-11-29
"""

from __future__ import annotations

from alembic import op

revision = "20261129_0016"
down_revision = "20261128_0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Not CONCURRENTLY: hypertables do not support it. Writes to the table wait while it builds.
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_quote_day_cover
          ON mkt.quote_snapshot (session_date, symbol, exchange_ts)
          INCLUDE (recv_ts, ts_source);
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS mkt.ix_quote_day_cover;")
