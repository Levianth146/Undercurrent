from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError

from undercurrent.normalize.models import DailyBar, QuoteSnapshot


def test_quote_requires_ts_source() -> None:
    with pytest.raises(ValidationError):
        QuoteSnapshot(  # type: ignore[call-arg]
            exchange_ts=datetime.now(UTC),
            recv_ts=datetime.now(UTC),
            symbol="FPT",
            session_date=date(2026, 11, 16),
            phase="ATO",
            payload_hash=b"\x00" * 32,
        )


def test_daily_bar_foreign_net() -> None:
    bar = DailyBar(
        symbol="FPT",
        session_date=date(2026, 11, 14),
        foreign_buy_val=Decimal("100"),
        foreign_sell_val=Decimal("40"),
        foreign_net_val=Decimal("60"),
        meta={"x": 1},
    )
    assert bar.foreign_net_val == Decimal("60")
