"""Incremental cycle fingerprint decisions."""

from __future__ import annotations

from datetime import date
from unittest.mock import MagicMock, patch

from undercurrent.cycle.runner import _decide, plan_cycle
from undercurrent.ops.stage_run import mark_engine_dirty_from


def test_decide_new_changed_clean() -> None:
    assert _decide(None, "fp1", force=False) == "NEW"
    assert _decide("fp1", "fp1", force=False) == "CLEAN"
    assert _decide("fp1", "fp2", force=False) == "FINGERPRINT_CHANGED"
    assert _decide("DIRTY:fp1", "fp1", force=False) == "FINGERPRINT_CHANGED"
    assert _decide("fp1", "fp1", force=True) == "FINGERPRINT_CHANGED"


def test_plan_second_run_all_clean() -> None:
    """Second plan with matching stored fingerprints → CLEAN for all stages."""
    d = date(2026, 11, 16)

    def fake_get(_conn, *, session_date, stage):  # noqa: ANN001
        return {
            "input_fingerprint": f"fp-{session_date}-{stage}",
            "status": "ok",
        }

    with (
        patch("undercurrent.cycle.runner.make_engine") as me,
        patch("undercurrent.cycle.runner.get_stage_run", side_effect=fake_get),
        patch("undercurrent.cycle.runner.ssi_fingerprint", return_value="fp-2026-11-16-ssi"),
        patch("undercurrent.cycle.runner.ingest_fingerprint", return_value="fp-2026-11-16-ingest"),
        patch("undercurrent.cycle.runner.engine_fingerprint", return_value="fp-2026-11-16-engine"),
        patch("undercurrent.bars.grid.read_conn_universe", return_value={"equities": ["VIC"]}),
        patch("undercurrent.cycle.runner.get_settings") as gs,
    ):
        gs.return_value.analytics_config = "configs/analytics.yaml"
        gs.return_value.market_rules_config = "configs/market_rules.yaml"
        conn = MagicMock()
        me.return_value.connect.return_value.__enter__.return_value = conn
        plan = plan_cycle(
            through=d,
            from_date=d,
            bronze_root=MagicMock(),
            force=False,
        )
    assert all(dec == "CLEAN" for _d, _s, dec, _fp in plan)
    assert [s for _d, s, _dec, _fp in plan] == ["ssi", "ingest", "engine"]


def test_mark_engine_dirty_from_sql() -> None:
    conn = MagicMock()
    mark_engine_dirty_from(conn, from_date=date(2026, 11, 17))
    assert conn.execute.called
