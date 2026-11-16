"""F004 three-session replay harness.

Session dates (document when fixtures exist):
- 2026-11-16 — tests/fixtures/neo/bronze_slice_2026-11-16
- Additional dates: add under data_sample/ or fixtures when available.

Until three concrete bar sessions exist, this module verifies hash stability
on the in-memory Module A path for the primary date only and records the
intended set.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path

import yaml

from undercurrent.bars.builder import BarRow
from undercurrent.engine.foreign_flow_module import ForeignFlowModule
from undercurrent.engine.run_id import git_sha, make_run_id
from undercurrent.store.repositories import metrics_alerts_hash

SESSION_DATES = ["2026-11-16"]  # extend to 3 when fixtures available


def _minimal_bars(d: date) -> list[BarRow]:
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
            n_snapshots=1,
            quality_flags=[],
            market="HOSE",
        )
        base.update(kw)
        return BarRow(**base)  # type: ignore[arg-type]

    return [
        _bar(
            symbol="HPG",
            bar_sec=60,
            bar_end=datetime(d.year, d.month, d.day, 2, 31, tzinfo=UTC),
            session_date=d,
            slot=1,
            last_px=27000.0,
            mid_px=27000.0,
            vol=100,
            val=2_700_000.0,
            f_buy_val=100_000.0,
            f_sell_val=0.0,
        )
    ]


def test_documented_session_list() -> None:
    assert "2026-11-16" in SESSION_DATES


def test_hash_stable_per_available_session() -> None:
    analytics = yaml.safe_load(Path("configs/analytics.yaml").read_text(encoding="utf-8"))
    for ds in SESSION_DATES:
        d = date.fromisoformat(ds)
        ch = "cfg"
        rid = make_run_id(mode="REPLAY", session_date=ds, git=git_sha(), cfg_hash=ch)
        bars = _minimal_bars(d)

        def once(
            session: date = d,
            cfg: str = ch,
            run: str = rid,
            bar_list: list[BarRow] = bars,
        ) -> str:
            m = ForeignFlowModule(
                session_date=session, config_hash=cfg, run_id=run, analytics=analytics
            )
            m.process_bars(bar_list)
            return metrics_alerts_hash(m.metrics, m.alerts)

        assert once() == once()
