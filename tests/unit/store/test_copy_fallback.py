"""COPY fallback must WARN and be countable; must stay 0 on the dev schema."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from unittest.mock import patch

import pytest

from undercurrent.normalize.models import QuoteSnapshot
from undercurrent.store import copy_stats
from undercurrent.store.db import make_engine
from undercurrent.store.repositories import insert_quotes


def _sample_quote() -> QuoteSnapshot:
    ts = datetime(2026, 11, 16, 3, 0, tzinfo=UTC)
    return QuoteSnapshot(
        exchange_ts=ts,
        recv_ts=ts,
        symbol="ZZTEST",
        provider="NEO",
        session_date=date(2026, 11, 16),
        phase="CONT",
        ts_source="RECV",
        payload_hash=b"\x01" * 32,
        bronze_ref="test:1",
        last_px=Decimal("10000"),
        last_vol=100,
        cum_vol=100,
        cum_val=Decimal("1000000"),
        quality_flags=[],
    )


def test_copy_fallback_notes_and_warns(capsys: pytest.CaptureFixture[str]) -> None:
    copy_stats.reset_copy_fallbacks()
    copy_stats.note_copy_fallback("mkt.quote_snapshot", RuntimeError("boom"))
    assert copy_stats.copy_fallback_count() == 1
    err = capsys.readouterr().out
    assert "WARNING: COPY fallback table=mkt.quote_snapshot" in err
    copy_stats.reset_copy_fallbacks()


def test_insert_quotes_copy_fallback_path(capsys: pytest.CaptureFixture[str]) -> None:
    copy_stats.reset_copy_fallbacks()
    eng = make_engine()
    with (
        patch(
            "undercurrent.store.copy_insert.insert_quotes_copy",
            side_effect=RuntimeError("no binary copy"),
        ),
        eng.begin() as conn,
    ):
        n = insert_quotes(conn, [_sample_quote()])
        assert n >= 0
    assert copy_stats.copy_fallback_count() == 1
    out = capsys.readouterr().out
    assert "WARNING: COPY fallback table=mkt.quote_snapshot" in out
    copy_stats.reset_copy_fallbacks()


def test_dev_schema_copy_quotes_no_fallback() -> None:
    """Against the live/dev DB, COPY must succeed (fallback count stays 0)."""
    copy_stats.reset_copy_fallbacks()
    eng = make_engine()
    try:
        with eng.begin() as conn:
            insert_quotes(conn, [_sample_quote()])
            conn.execute(
                __import__("sqlalchemy").text(
                    "DELETE FROM mkt.quote_snapshot WHERE symbol = 'ZZTEST'"
                )
            )
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"db unavailable: {exc}")
    assert copy_stats.copy_fallback_count() == 0, copy_stats.copy_fallback_events()
