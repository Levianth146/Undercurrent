"""F002 silver schema from docs/schema.sql

Revision ID: 20261116_0001
Revises:
Create Date: 2026-11-16
"""

from __future__ import annotations

from pathlib import Path

from alembic import op

revision = "20261116_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    root = Path(__file__).resolve().parents[5]  # repo root
    schema = (root / "docs" / "schema.sql").read_text(encoding="utf-8")
    # Execute statement-by-statement; skip empty / comment-only chunks
    buf: list[str] = []
    for line in schema.splitlines():
        if line.strip().startswith("--"):
            continue
        buf.append(line)
        if line.rstrip().endswith(";"):
            stmt = "\n".join(buf).strip()
            buf = []
            if stmt:
                op.execute(stmt)
    if buf:
        stmt = "\n".join(buf).strip()
        if stmt:
            op.execute(stmt)


def downgrade() -> None:
    op.execute("DROP SCHEMA IF EXISTS ops CASCADE")
    op.execute("DROP SCHEMA IF EXISTS risk CASCADE")
    op.execute("DROP SCHEMA IF EXISTS exec CASCADE")
    op.execute("DROP SCHEMA IF EXISTS analytics CASCADE")
    op.execute("DROP SCHEMA IF EXISTS deriv CASCADE")
    op.execute("DROP SCHEMA IF EXISTS flow CASCADE")
    op.execute("DROP SCHEMA IF EXISTS mkt CASCADE")
    op.execute("DROP SCHEMA IF EXISTS ref CASCADE")
