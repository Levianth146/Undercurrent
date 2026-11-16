"""Front-month futures context from REST lastTradingDate + bar nets."""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

from undercurrent.bars.builder import BarRow
from undercurrent.engine.futures_context import net_over_bars, resolve_front_month

HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def test_resolve_front_month_smallest_ltd() -> None:
    rows = [
        {"symbol": "41I1GC000", "lastTradingDate": "17/12/2026"},
        {"symbol": "41I1GB000", "lastTradingDate": "19/11/2026"},
        {"symbol": "41I1H3000", "lastTradingDate": "18/03/2027"},
    ]
    front = resolve_front_month(
        session_date=date(2026, 11, 16),
        universe_futures=["41I1GC000", "41I1GB000"],
        detail_rows=rows,
    )
    assert front == "41I1GB000"


def test_net_over_bars_contracts_and_vnd() -> None:
    ts = datetime(2026, 11, 16, 10, 0, tzinfo=HCM)
    bars = [
        BarRow(
            symbol="41I1GB000",
            bar_sec=60,
            bar_end=ts,
            session_date=date(2026, 11, 16),
            slot=0,
            last_px=1850.0,
            mid_px=1850.0,
            vol=10,
            val=18500.0,
            f_buy_val=100.0,
            f_sell_val=40.0,
            spread_ticks_twa=None,
            depth_bid_vnd_twa=None,
            depth_ask_vnd_twa=None,
            obi_twa=None,
            wobi_twa=None,
            ofi=None,
            cancel_bid=None,
            cancel_ask=None,
            exec_bid=None,
            exec_ask=None,
            open_interest=1,
            n_snapshots=1,
            f_buy_vol=5,
            f_sell_vol=2,
        ),
        BarRow(
            symbol="41I1GB000",
            bar_sec=60,
            bar_end=ts,
            session_date=date(2026, 11, 16),
            slot=1,
            last_px=1851.0,
            mid_px=1851.0,
            vol=10,
            val=18510.0,
            f_buy_val=50.0,
            f_sell_val=80.0,
            spread_ticks_twa=None,
            depth_bid_vnd_twa=None,
            depth_ask_vnd_twa=None,
            obi_twa=None,
            wobi_twa=None,
            ofi=None,
            cancel_bid=None,
            cancel_ask=None,
            exec_bid=None,
            exec_ask=None,
            open_interest=1,
            n_snapshots=1,
            f_buy_vol=1,
            f_sell_vol=4,
        ),
    ]
    net_c, net_v = net_over_bars(bars, symbol="41I1GB000")
    assert net_c == (5 - 2) + (1 - 4)
    assert net_v == (100.0 - 40.0) + (50.0 - 80.0)
