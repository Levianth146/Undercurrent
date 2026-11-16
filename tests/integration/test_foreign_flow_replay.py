"""F004 integration: Module A hash stability on bronze-slice bars (undercurrent_test)."""

from __future__ import annotations

from datetime import UTC, date
from pathlib import Path

import pytest
import yaml
from sqlalchemy.engine import Engine

from undercurrent.engine.foreign_flow_module import ForeignFlowModule
from undercurrent.engine.run_id import git_sha, make_run_id
from undercurrent.store.repositories import metrics_alerts_hash

FIXTURE = Path("tests/fixtures/neo/bronze_slice_2026-11-16")


@pytest.mark.usefixtures("test_database")
def test_module_a_hash_stable_on_hand_bars(db_engine: Engine, test_database: str) -> None:
    """Minimal in-memory bars → two Module A passes → equal hash."""
    _ = db_engine, test_database
    analytics = yaml.safe_load(Path("configs/analytics.yaml").read_text(encoding="utf-8"))
    d = date(2026, 11, 16)
    ch = "testcfg"
    run_id = make_run_id(mode="REPLAY", session_date="2026-11-16", git=git_sha(), cfg_hash=ch)

    from datetime import datetime

    from undercurrent.bars.builder import BarRow

    def _bar(**kw: object) -> BarRow:
        base = dict(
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
            n_snapshots=0,
            quality_flags=[],
            market="HOSE",
        )
        base.update(kw)
        return BarRow(**base)  # type: ignore[arg-type]

    bars = [
        _bar(
            symbol="HPG",
            bar_sec=60,
            bar_end=datetime(2026, 11, 16, 2, 31, tzinfo=UTC),
            session_date=d,
            slot=1,
            last_px=27000.0,
            mid_px=27000.0,
            vol=0,
            val=0.0,
            f_buy_val=0.0,
            f_sell_val=0.0,
            quality_flags=["no_trade"],
        ),
        _bar(
            symbol="HPG",
            bar_sec=60,
            bar_end=datetime(2026, 11, 16, 2, 32, tzinfo=UTC),
            session_date=d,
            slot=2,
            last_px=27050.0,
            mid_px=27050.0,
            vol=1000,
            val=27_050_000.0,
            f_buy_val=5_000_000.0,
            f_sell_val=1_000_000.0,
            n_snapshots=1,
        ),
    ]

    def run_once() -> str:
        mod = ForeignFlowModule(
            session_date=d, config_hash=ch, run_id=run_id, analytics=analytics
        )
        mod.process_bars(bars)
        return metrics_alerts_hash(mod.metrics, mod.alerts)

    assert run_once() == run_once()
    # coverage: metrics written for equity minutes
    mod = ForeignFlowModule(
        session_date=d, config_hash=ch, run_id=run_id, analytics=analytics
    )
    mod.process_bars(bars)
    assert len(mod.metrics) >= 8  # 2 bars × 8 names
    assert not any(
        a for a in mod.alerts if "FOREIGN_SEED" in str(a.get("explanation"))
    )


@pytest.mark.skipif(not FIXTURE.exists(), reason="bronze slice fixture missing")
def test_fixture_path_noted() -> None:
    assert FIXTURE.is_dir()
