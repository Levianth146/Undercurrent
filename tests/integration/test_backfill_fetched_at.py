"""One-off: fill ref.daily_bar.fetched_at from bronze without touching values."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.engine import Engine
from tests.helpers.db_scratch import assert_not_dev_database

from undercurrent.collector.bronze_models import BronzeFrameRecord
from undercurrent.collector.bronze_writer import BronzeWriter
from undercurrent.normalize.models import DailyBar
from undercurrent.store.backfill_fetched_at import backfill_fetched_at
from undercurrent.store.repositories import ensure_instrument, upsert_daily_bars

_SYM = "ZZBKF"


def _ts(day: int) -> datetime:
    return datetime.fromisoformat(f"2032-04-{day:02d}T16:00:00+07:00")


def _fetch(root: Path, day: int, closes: dict[str, float]) -> None:
    rows = [
        {"symbol": _SYM, "trading_date": d, "close_price": px, "total_match": 5}
        for d, px in closes.items()
    ]
    BronzeWriter(root).write(
        BronzeFrameRecord(
            provider="SSI", topic="ssi_daily", recv_ts=_ts(day),
            session_date=_ts(day).date(), conn_id=f"c{day}", seq=0, encoding="json",
            payload_json={"data": rows}, key=_SYM, request={"symbol": _SYM}, v=1,
        )
    )


@pytest.fixture
def seeded(db_engine: Engine, tmp_path: Path) -> Iterator[tuple[Engine, Path]]:
    def _wipe() -> None:
        with db_engine.begin() as conn:
            assert_not_dev_database(conn)
            conn.execute(text("DELETE FROM ref.daily_bar WHERE symbol = :s"), {"s": _SYM})
            conn.execute(text("DELETE FROM ref.instrument WHERE symbol = :s"), {"s": _SYM})

    _wipe()
    # 04-01: same value in both fetches. 04-02: DB still holds the older value.
    # 04-05: matches no fetch. 3 decimals are rounded by the column, as for FPT.
    _fetch(tmp_path, 10, {"2032/04/01": 10.123, "2032/04/02": 20, "2032/04/05": 30})
    _fetch(tmp_path, 12, {"2032/04/01": 10.123, "2032/04/02": 21, "2032/04/05": 31})
    with db_engine.begin() as conn:
        ensure_instrument(conn, _SYM, "HOSE", "EQUITY")
        upsert_daily_bars(
            conn,
            [
                DailyBar(symbol=_SYM, session_date=date(2032, 4, d), close_px=Decimal(px),
                         volume=5)
                for d, px in ((1, "10.123"), (2, "20"), (5, "99"))
            ],
        )
    yield db_engine, tmp_path
    _wipe()


def _rows(engine: Engine) -> list[tuple[Decimal, datetime | None]]:
    with engine.connect() as conn:
        return [
            (r.close_px, r.fetched_at)
            for r in conn.execute(
                text(
                    "SELECT close_px, fetched_at FROM ref.daily_bar WHERE symbol=:s "
                    "ORDER BY session_date"
                ),
                {"s": _SYM},
            )
        ]


def test_dry_run_reports_and_writes_nothing(seeded) -> None:
    engine, root = seeded
    report = backfill_fetched_at(engine, root, apply=False)
    assert (report.null_before, report.filled, report.older_match, report.unmatched) == (
        3, 2, 1, 1,
    )
    assert [r[1] for r in _rows(engine)] == [None, None, None]


def test_apply_takes_newest_matching_fetch_and_keeps_values(seeded) -> None:
    engine, root = seeded
    values = [r[0] for r in _rows(engine)]
    backfill_fetched_at(engine, root, apply=True)
    assert [r[0] for r in _rows(engine)] == values
    assert [r[1] for r in _rows(engine)] == [_ts(12), _ts(10), None]
    assert backfill_fetched_at(engine, root, apply=True).filled == 0  # idempotent
