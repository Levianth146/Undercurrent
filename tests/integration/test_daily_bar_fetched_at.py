"""fetched_at guard: an older SSI fetch never overwrites a newer one."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from itertools import permutations
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine
from tests.helpers.db_scratch import assert_not_dev_database

from undercurrent.normalize.models import DailyBar
from undercurrent.ops.stage_run import upsert_stage_run
from undercurrent.store.bronze_reader import BronzeRecord
from undercurrent.store.pipeline import _handle_ssi
from undercurrent.store.repositories import ensure_instrument, upsert_daily_bars

_SYM = "ZZFET"
_BAR_DAY = date(2032, 3, 1)
_SESSION = date(2032, 3, 2)
_T0 = datetime(2032, 3, 1, 9, 0, tzinfo=UTC)


def _bar(fetched_at: datetime | None, *, close: int = 100, foreign: int = 0) -> DailyBar:
    return DailyBar(
        symbol=_SYM,
        session_date=_BAR_DAY,
        close_px=Decimal(close),
        volume=10,
        value_vnd=Decimal(1_000),
        foreign_buy_val=Decimal(foreign),
        meta={},
        fetched_at=fetched_at,
    )


def _cleanup(conn: Connection) -> None:
    assert_not_dev_database(conn)
    conn.execute(text("DELETE FROM ref.daily_bar WHERE symbol = :s"), {"s": _SYM})
    conn.execute(text("DELETE FROM ref.instrument WHERE symbol = :s"), {"s": _SYM})
    conn.execute(text("DELETE FROM ops.stage_run WHERE session_date = :d"), {"d": _SESSION})


@pytest.fixture
def db_conn(db_engine: Engine) -> Iterator[Connection]:
    with db_engine.begin() as conn:
        _cleanup(conn)
        ensure_instrument(conn, _SYM, "HOSE", "EQUITY")
        yield conn
        _cleanup(conn)


def _stored(conn: Connection) -> tuple[Decimal, Decimal, datetime | None]:
    row = conn.execute(
        text(
            "SELECT close_px, foreign_buy_val, fetched_at FROM ref.daily_bar "
            "WHERE symbol = :s"
        ),
        {"s": _SYM},
    ).one()
    return row.close_px, row.foreign_buy_val, row.fetched_at


def _clean_session(conn: Connection) -> None:
    upsert_stage_run(
        conn,
        session_date=_SESSION,
        stage="engine",
        input_fingerprint="sha256:clean",
        output_hashes={},
        status="ok",
        started_at=_T0,
        finished_at=_T0,
    )


def _session_status(conn: Connection) -> str:
    return str(
        conn.execute(
            text("SELECT status FROM ops.stage_run WHERE session_date = :d AND stage='engine'"),
            {"d": _SESSION},
        ).scalar_one()
    )


def _h(hours: int) -> datetime:
    return _T0 + timedelta(hours=hours)


def test_older_fetch_never_overwrites_newer(db_conn) -> None:
    upsert_daily_bars(db_conn, [_bar(_h(2), close=98)])
    _clean_session(db_conn)
    assert upsert_daily_bars(db_conn, [_bar(_h(1), close=100)]) == 0
    assert _stored(db_conn) == (Decimal(98), Decimal(0), _h(2))
    assert _session_status(db_conn) == "ok"


def test_newer_fetch_overwrites(db_conn) -> None:
    upsert_daily_bars(db_conn, [_bar(_h(1), close=100)])
    assert upsert_daily_bars(db_conn, [_bar(_h(2), close=98)]) == 1
    assert _stored(db_conn) == (Decimal(98), Decimal(0), _h(2))


def test_identical_newer_fetch_advances_fetched_at_without_writing_content(db_conn) -> None:
    upsert_daily_bars(db_conn, [_bar(_h(1))])
    _clean_session(db_conn)
    assert upsert_daily_bars(db_conn, [_bar(_h(5))]) == 0  # no content change
    assert _stored(db_conn)[2] == _h(5)
    assert _session_status(db_conn) == "ok"
    # A file fetched in between must not win just because the content differed.
    upsert_daily_bars(db_conn, [_bar(_h(3), close=77)])
    assert _stored(db_conn) == (Decimal(100), Decimal(0), _h(5))


def test_unknown_fetch_time_cannot_overwrite_known(db_conn) -> None:
    upsert_daily_bars(db_conn, [_bar(_h(1))])
    assert upsert_daily_bars(db_conn, [_bar(None, close=77)]) == 0
    assert _stored(db_conn)[0] == Decimal(100)


def test_row_without_fetched_at_accepts_and_records_a_fetch(db_conn) -> None:
    upsert_daily_bars(db_conn, [_bar(None)])
    upsert_daily_bars(db_conn, [_bar(_h(1))])
    assert _stored(db_conn)[2] == _h(1)


def test_same_fetch_time_may_correct_itself(db_conn) -> None:
    upsert_daily_bars(db_conn, [_bar(_h(1))])
    assert upsert_daily_bars(db_conn, [_bar(_h(1), close=99)]) == 1
    assert _stored(db_conn)[0] == Decimal(99)


@pytest.mark.parametrize("order", list(permutations((1, 2, 3))))
def test_any_ingest_order_ends_with_the_newest_fetch(db_conn, order) -> None:
    fetches = {1: _bar(_h(1), close=100), 2: _bar(_h(2), close=100), 3: _bar(_h(3), close=98)}
    for i in order:
        upsert_daily_bars(db_conn, [fetches[i]])
    assert _stored(db_conn) == (Decimal(98), Decimal(0), _h(3))


def test_pipeline_stamps_fetched_at_from_bronze_recv_ts() -> None:
    rec = BronzeRecord(
        path=Path("x"),
        recv_ts=_h(7),
        seq=0,
        topic="ssi_daily",
        provider="SSI",
        payload={"data": [{"symbol": _SYM, "trading_date": "2032/03/01", "close_price": 1}]},
        raw_line=b"",
    )
    daily: list[DailyBar] = []
    _handle_ssi(rec, daily)
    assert daily[0].fetched_at == _h(7)
