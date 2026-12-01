"""``/v1/market`` futures sparkline: sampling in SQL equals sampling over every frame."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import text
from sqlalchemy.engine import Engine

from undercurrent.api.routers.market import _fut_spark

_HCM = ZoneInfo("Asia/Ho_Chi_Minh")
_DAY = date(2001, 1, 2)
_SYMBOL = "41ITEST00"
_START = datetime(2001, 1, 2, 9, 0, tzinfo=_HCM)

_INSERT = text(
    """
    INSERT INTO deriv.future_snapshot
      (exchange_ts, symbol, provider, recv_ts, session_date, ts_source, payload_hash, last_px)
    SELECT CAST(:start AS timestamptz) + make_interval(secs => i), :symbol, 'NEO',
           CAST(:start AS timestamptz) + make_interval(secs => i), :d, 'RECV',
           int4send(i), CASE WHEN i % 7 = 3 THEN NULL ELSE 1000 + i END
    FROM generate_series(0, :rows - 1) AS i
    """
)


def _sample_all(values: list[float]) -> list[float]:
    """The definition of the sparkline: at most 48 evenly stepped points."""
    if len(values) <= 48:
        return values
    step = max(1, len(values) // 48)
    return values[::step][:48]


@pytest.mark.usefixtures("test_database")
@pytest.mark.parametrize("rows", [0, 1, 56, 57, 111, 112, 113, 1000, 5003])
def test_fut_spark_matches_sampling_of_every_frame(db_engine: Engine, rows: int) -> None:
    priced = [float(1000 + i) for i in range(rows) if i % 7 != 3]
    with db_engine.connect() as conn:
        trans = conn.begin()
        try:
            conn.execute(
                _INSERT, {"start": _START, "symbol": _SYMBOL, "d": _DAY, "rows": rows}
            )
            got_all = _fut_spark(conn, session_date=_DAY, symbol=_SYMBOL, at=None)
            at = _START + timedelta(seconds=rows // 2)
            got_at = _fut_spark(conn, session_date=_DAY, symbol=_SYMBOL, at=at)
        finally:
            trans.rollback()
    assert got_all == _sample_all(priced)
    upto = [float(1000 + i) for i in range(rows) if i % 7 != 3 and i <= rows // 2]
    assert got_at == _sample_all(upto)
