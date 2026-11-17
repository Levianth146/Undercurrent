from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from undercurrent.execution.impact import BookLevel
from undercurrent.execution.pretrade import (
    BookSnapshot,
    default_paths,
    load_fees,
    load_limits,
    pretrade,
)

HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def test_inputs_echo_fields() -> None:
    lp, fp, _ = default_paths()
    limits, fees = load_limits(lp), load_fees(fp)
    ts = datetime(2026, 11, 16, 10, 0, tzinfo=HCM)
    book = BookSnapshot(
        exchange_ts=ts,
        recv_ts=ts,
        phase="CONT_AM",
        bids=(BookLevel(Decimal("100"), 100),),
        asks=(BookLevel(Decimal("101"), 100),),
        ceil_px=Decimal("110"),
        floor_px=Decimal("90"),
    )
    r = pretrade(
        symbol="VIC",
        side="BUY",
        notional_vnd=Decimal("1000000"),
        as_of=ts,
        book=book,
        adv20_vnd=Decimal("1e12"),
        sigma_d=0.02,
        portfolio=None,
        limits=limits,
        fees=fees,
        universe=["VIC"],
    )
    echo = r.inputs_echo
    keys = (
        "symbol",
        "side",
        "notional_vnd",
        "quantity",
        "limit_px",
        "rho",
        "as_of",
        "config_hash",
    )
    for k in keys:
        assert k in echo
    r2 = pretrade(
        symbol="VIC",
        side="BUY",
        notional_vnd=Decimal("1000000"),
        as_of=ts,
        book=book,
        adv20_vnd=Decimal("1e12"),
        sigma_d=0.02,
        portfolio=None,
        limits=limits,
        fees=fees,
        universe=["VIC"],
    )
    assert r.result_hash == r2.result_hash
