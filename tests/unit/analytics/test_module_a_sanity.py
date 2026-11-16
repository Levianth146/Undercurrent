"""Sanity: many quiet/active bars must not explode alert counts or |z|."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import yaml

from undercurrent.bars.builder import BarRow
from undercurrent.engine.foreign_flow_module import ForeignFlowModule


def _bar(sym: str, i: int, *, dnfv: float, no_trade: bool = False) -> BarRow:
    d = date(2026, 11, 16)
    ts = datetime(2026, 11, 16, 2, 30, tzinfo=UTC) + timedelta(minutes=i)
    flags = ["no_trade"] if no_trade else []
    fb = dnfv if dnfv > 0 else 0.0
    fs = -dnfv if dnfv < 0 else 0.0
    return BarRow(
        symbol=sym,
        bar_sec=60,
        bar_end=ts,
        session_date=d,
        slot=i,
        last_px=27000.0,
        mid_px=27000.0 + i,
        vol=0 if no_trade else 1000,
        val=0.0 if no_trade else 27_000_000.0,
        f_buy_val=fb,
        f_sell_val=fs,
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
        open_interest=None,
        n_snapshots=0 if no_trade else 1,
        quality_flags=flags,
        market="HOSE",
    )


def test_alert_count_bounded_and_z_clipped() -> None:
    analytics = yaml.safe_load(Path("configs/analytics.yaml").read_text(encoding="utf-8"))
    bars: list[BarRow] = []
    # 60 quiet + 60 with modest flow for 2 symbols
    for sym in ("HPG", "FPT"):
        for i in range(60):
            bars.append(_bar(sym, i, dnfv=0.0, no_trade=True))
        for i in range(60, 120):
            bars.append(_bar(sym, i, dnfv=80_000_000.0))  # ~1.6× floor

    mod = ForeignFlowModule(
        session_date=date(2026, 11, 16),
        config_hash="t",
        run_id="REPLAY-t",
        analytics=analytics,
        # synthetic daily σ so classification can run
        sigma_d_by_symbol={"HPG": 0.02, "FPT": 0.02},
    )
    mod.process_bars(bars)
    assert mod.summary is not None
    # edge-triggered: far fewer than bar-count
    assert mod.summary.alerts_total < 40
    assert mod.summary.max_abs_z < 50.0
    assert mod.summary.max_s_pos < 100.0
    # one row per alert object
    keys = {(a["symbol"], a["alert_type"], a["ts"]) for a in mod.alerts}
    assert len(keys) == len(mod.alerts)
