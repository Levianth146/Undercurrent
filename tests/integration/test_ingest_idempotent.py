"""Idempotent ingest — requires UNDERCURRENT_ITEST=1 and migrated db."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

from undercurrent.common.settings import get_settings
from undercurrent.store.ingest import run_ingest

RUN = os.environ.get("UNDERCURRENT_ITEST") == "1"
SLICE = Path("tests/fixtures/neo/bronze_slice_2026-11-16")


@pytest.mark.skipif(not RUN, reason="Set UNDERCURRENT_ITEST=1 with migrated compose db")
def test_reingest_no_new_quotes() -> None:
    eng = create_engine(get_settings().database_url)
    run_ingest(session_date="2026-11-16", bronze_root=SLICE)
    with eng.connect() as conn:
        before = int(conn.execute(text("SELECT count(*) FROM mkt.quote_snapshot")).scalar_one())
    run_ingest(session_date="2026-11-16", bronze_root=SLICE)
    with eng.connect() as conn:
        after = int(conn.execute(text("SELECT count(*) FROM mkt.quote_snapshot")).scalar_one())
    assert after == before
