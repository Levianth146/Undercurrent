"""Covering index on deriv.future_snapshot for the /v1/market/{date} day queries.

The hypertable is partitioned on exchange_ts, so a session_date filter cannot exclude
chunks. The front-month count and the sparkline read every chunk, and the session-open
lookup walked the exchange_ts index through all earlier days, so it grew with each new
day. With this index another day costs one index probe, and the count and the sparkline
are index-only. Read path only: no rows change.

Revision ID: 20261201_0017
Revises: 20261129_0016
Create Date: 2026-12-01
"""

from __future__ import annotations

from alembic import op

revision = "20261201_0017"
down_revision = "20261129_0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Not CONCURRENTLY: hypertables do not support it. Writes to the table wait while it builds.
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_future_day_cover
          ON deriv.future_snapshot (session_date, symbol, exchange_ts)
          INCLUDE (last_px);
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS deriv.ix_future_day_cover;")
