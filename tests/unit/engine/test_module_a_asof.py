"""foreign-flow-v6 — FORMULAS §A7 / §A10: room and futures context are as of each bar."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
import yaml

from undercurrent.bars.builder import BarRow
from undercurrent.engine.foreign_flow_module import ForeignFlowModule
from undercurrent.engine.futures_context import FuturesContextSeries
from undercurrent.engine.room_asof import RoomAsOf
from undercurrent.store.repositories import metrics_alerts_hash

DAY = date(2026, 11, 16)
OPEN = datetime(2026, 11, 16, 2, 30, tzinfo=UTC)
FUT = "41I1GB000"


def minute(i: int, seconds: float = 0.0) -> datetime:
    return OPEN + timedelta(minutes=i, seconds=seconds)


def bar(symbol: str, end: datetime, *, buy: float | None, sell: float | None, sec: int = 60,
        buy_vol: int | None = None, sell_vol: int | None = None, i: int = 0) -> BarRow:
    return BarRow(
        symbol=symbol, bar_sec=sec, bar_end=end, session_date=DAY, slot=i,
        last_px=27_000.0, mid_px=27_000.0 + i, vol=1000, val=27_000_000.0,
        f_buy_val=buy, f_sell_val=sell, spread_ticks_twa=None, depth_bid_vnd_twa=None,
        depth_ask_vnd_twa=None, obi_twa=None, wobi_twa=None, ofi=None, cancel_bid=None,
        cancel_ask=None, exec_bid=None, exec_ask=None, open_interest=None, n_snapshots=1,
        quality_flags=[], market="HOSE", f_buy_vol=buy_vol, f_sell_vol=sell_vol,
    )


# --- room -------------------------------------------------------------------


def test_room_is_empty_before_the_first_update() -> None:
    room = RoomAsOf()
    room.observe("HPG", minute(2, 30), remaining=80, total=100)
    assert room.at("HPG", minute(1)) == (None, None)
    assert room.at("HPG", minute(2)) == (None, None)
    assert room.at("HPG", minute(3)) == (80.0, 100.0)
    assert room.at("FPT", minute(3)) == (None, None)


def test_update_exactly_at_bar_end_is_excluded() -> None:
    room = RoomAsOf()
    room.observe("HPG", minute(1, 10), remaining=80, total=100)
    room.observe("HPG", minute(2), remaining=10, total=100)  # == bar end
    assert room.at("HPG", minute(2)) == (80.0, 100.0)
    assert room.at("HPG", minute(3)) == (10.0, 100.0)
    room.observe("HPG", minute(3) - timedelta(microseconds=1), remaining=9, total=None)
    assert room.at("HPG", minute(3)) == (9.0, 100.0)  # total carried


def test_room_keeps_one_value_per_symbol_minute() -> None:
    room = RoomAsOf()
    for tick in range(6000):  # 100 updates a second for one minute
        room.observe("HPG", minute(1, tick / 100), remaining=6000 - tick, total=10_000)
    assert room.size() == 1
    assert room.at("HPG", minute(2)) == (1.0, 10_000.0)


def test_out_of_order_update_never_becomes_visible_earlier() -> None:
    room = RoomAsOf()
    room.observe("HPG", minute(3, 1), remaining=50, total=100)
    room.observe("HPG", minute(1, 1), remaining=40, total=100)  # late arrival
    assert room.at("HPG", minute(2)) == (None, None)
    assert room.at("HPG", minute(4)) == (40.0, 100.0)


def test_room_query_needs_a_whole_minute() -> None:
    with pytest.raises(ValueError, match="minute"):
        RoomAsOf().at("HPG", minute(1, 15))


# --- futures context --------------------------------------------------------


def futures_bars(n: int = 4) -> list[BarRow]:
    """Per minute i: 60s net = +10·i VND / +i contracts, plus the same flow as 15s bars."""
    out: list[BarRow] = []
    for i in range(1, n + 1):
        out.append(bar(FUT, minute(i), buy=10.0 * i, sell=0.0, buy_vol=i, sell_vol=0))
        out.append(
            bar(FUT, minute(i), sec=15, buy=10.0 * i, sell=0.0, buy_vol=i, sell_vol=0)
        )
    return out


def test_futures_context_counts_one_resolution_up_to_the_bar_end() -> None:
    series = FuturesContextSeries(FUT, futures_bars())
    # minutes 1..2: 10 + 20 VND, 1 + 2 contracts; 15s bars ignored
    ctx = series.at(minute(2))
    assert (ctx.symbol, ctx.net_vnd, ctx.net_contracts) == (FUT, 30.0, 3.0)
    assert series.at(minute(4)).net_vnd == 100.0
    assert series.at(minute(0)).net_vnd is None


def test_futures_context_ignores_later_bars_and_input_order() -> None:
    full = FuturesContextSeries(FUT, list(reversed(futures_bars(6))))
    cut = FuturesContextSeries(FUT, futures_bars(3))
    for i in range(4):
        assert full.at(minute(i)) == cut.at(minute(i))


def test_futures_context_without_a_front_month_is_empty() -> None:
    ctx = FuturesContextSeries(None, futures_bars()).at(minute(3))
    assert (ctx.symbol, ctx.net_vnd, ctx.net_contracts) == (None, None, None)


# --- module A: truncating the future changes nothing earlier -----------------

N, CUT = 90, 60


def _run(last: int) -> ForeignFlowModule:
    analytics = yaml.safe_load(Path("configs/analytics.yaml").read_text(encoding="utf-8"))
    # quiet half hour, then steady buying so classification alerts open
    equity = [
        bar("HPG", minute(i), i=i,
            buy=0.0 if i <= 30 else 900_000_000.0 + i * 1_000_000, sell=0.0)
        for i in range(1, last + 1)
    ]
    room = RoomAsOf()
    for i in range(5, last):  # first update inside minute 6; last one inside the last bar
        room.observe("HPG", minute(i, 20), remaining=1000 - i, total=2000)
    mod = ForeignFlowModule(
        session_date=DAY, config_hash="t", run_id="REPLAY-t", analytics=analytics,
        sigma_d_by_symbol={"HPG": 0.02}, room=room,
        futures=FuturesContextSeries(FUT, futures_bars(last)),
    )
    mod.process_bars(equity)
    return mod


def _ru_rows(mod: ForeignFlowModule) -> dict[datetime, float | None]:
    return {m["ts"]: m["value"] for m in mod.metrics if m["name"] == "A.ru"}


def test_module_a_metrics_do_not_depend_on_later_data() -> None:
    full, cut = _run(N), _run(CUT)
    assert [m for m in full.metrics if m["ts"] <= minute(CUT)] == cut.metrics
    ru = _ru_rows(full)
    assert [ru[minute(i)] for i in range(1, 6)] == [None] * 5
    # bar ending minute 6 has seen the update from minute 5 only: 1 − 995/2000
    assert ru[minute(6)] == pytest.approx(1 - 995 / 2000)
    # bar ending minute CUT: latest update is from minute CUT − 1
    assert ru[minute(CUT)] == pytest.approx(1 - (1000 - (CUT - 1)) / 2000)


def test_alert_explanation_is_as_of_its_own_bar() -> None:
    mod = _run(N)
    assert mod.alerts, "scenario must raise at least one alert"
    ru = _ru_rows(mod)
    series = FuturesContextSeries(FUT, futures_bars(N))
    for alert in mod.alerts:
        exp = alert["explanation"]
        data_ts = datetime.fromisoformat(exp["data_time_hcm"])
        assert exp["ru"] == ru[data_ts]
        assert exp["futures_context"] == series.at(data_ts).model_dump()


def test_module_a_v6_replay_is_deterministic() -> None:
    a, b = _run(N), _run(N)
    assert metrics_alerts_hash(a.metrics, a.alerts) == metrics_alerts_hash(b.metrics, b.alerts)
