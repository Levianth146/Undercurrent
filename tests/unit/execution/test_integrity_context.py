from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from undercurrent.execution.impact import BookLevel
from undercurrent.execution.pretrade import (
    BookSnapshot,
    IntegrityContext,
    default_paths,
    load_fees,
    load_limits,
    pretrade,
)

HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def test_no_haircut_on_q_vis() -> None:
    lp, fp, _ = default_paths()
    limits, fees = load_limits(lp), load_fees(fp)
    ts = datetime(2026, 11, 16, 13, 0, tzinfo=HCM)
    asks = [
        BookLevel(Decimal("100"), 500),
        BookLevel(Decimal("101"), 500),
        BookLevel(Decimal("102"), 500),
    ]
    book = BookSnapshot(
        exchange_ts=ts,
        recv_ts=ts,
        phase="CONT_PM",
        bids=(BookLevel(Decimal("99"), 500),),
        asks=tuple(asks),
        ceil_px=Decimal("120"),
        floor_px=Decimal("80"),
    )
    kwargs = dict(
        symbol="VIC",
        side="BUY",
        quantity=2000,
        as_of=ts,
        book=book,
        adv20_vnd=Decimal("1e12"),
        sigma_d=0.02,
        portfolio=None,
        limits=limits,
        fees=fees,
        universe=["VIC"],
    )
    base = pretrade(**kwargs)  # type: ignore[arg-type]
    flagged = pretrade(
        **kwargs,  # type: ignore[arg-type]
        integrity=IntegrityContext(visible_depth_unreliable=True, pulled_qty=500),
    )
    assert flagged.Q_vis == base.Q_vis
    assert "VISIBLE_DEPTH_UNRELIABLE" in flagged.flags
