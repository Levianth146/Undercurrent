"""Cycle dirtiness: order on D → engine dirty from D; config bump → all dirty."""

from __future__ import annotations

from datetime import date
from unittest.mock import MagicMock, patch

from undercurrent.cycle.runner import plan_cycle


def test_order_on_17_marks_engine_17_and_18_changed() -> None:
    """Simulated: ledger fp changes on 17+ → engine FINGERPRINT_CHANGED for 17,18."""

    def engine_fp(_conn, *, session_date, **_kw):  # noqa: ANN001
        # Order submitted on 17 dirties ledger from 17 onward
        tag = "NEW" if session_date >= date(2026, 11, 17) else "OLD"
        return f"fp-engine-{session_date.isoformat()}-{tag}"

    def fake_get(_conn, *, session_date, stage):  # noqa: ANN001
        # stored old engine fps for all; ingest/ssi match
        if stage == "engine":
            return {"input_fingerprint": f"fp-engine-{session_date.isoformat()}-OLD"}
        return {"input_fingerprint": f"fp-{session_date.isoformat()}-{stage}"}

    with (
        patch("undercurrent.cycle.runner.make_engine") as me,
        patch("undercurrent.cycle.runner.get_stage_run", side_effect=fake_get),
        patch(
            "undercurrent.cycle.runner.ssi_fingerprint",
            side_effect=lambda _b, ds: f"fp-{ds}-ssi",
        ),
        patch(
            "undercurrent.cycle.runner.ingest_fingerprint",
            side_effect=lambda _b, ds, **_k: f"fp-{ds}-ingest",
        ),
        patch("undercurrent.cycle.runner.engine_fingerprint", side_effect=engine_fp),
        patch("undercurrent.bars.grid.read_conn_universe", return_value={"equities": ["VIC"]}),
        patch("undercurrent.cycle.runner.get_settings") as gs,
    ):
        gs.return_value.analytics_config = "configs/analytics.yaml"
        gs.return_value.market_rules_config = "configs/market_rules.yaml"
        conn = MagicMock()
        me.return_value.connect.return_value.__enter__.return_value = conn
        plan = plan_cycle(
            through=date(2026, 11, 18),
            from_date=date(2026, 11, 16),
            bronze_root=MagicMock(),
            force=False,
        )
    by = {(d, s): dec for d, s, dec, _fp in plan}
    assert by[(date(2026, 11, 16), "engine")] == "CLEAN"
    assert by[(date(2026, 11, 17), "engine")] == "FINGERPRINT_CHANGED"
    assert by[(date(2026, 11, 18), "engine")] == "FINGERPRINT_CHANGED"
    assert by[(date(2026, 11, 17), "ingest")] == "CLEAN"


def test_config_bump_all_engine_changed() -> None:
    def fake_get(_conn, *, session_date, stage):  # noqa: ANN001
        return {"input_fingerprint": f"fp-{session_date}-{stage}"}

    with (
        patch("undercurrent.cycle.runner.make_engine") as me,
        patch("undercurrent.cycle.runner.get_stage_run", side_effect=fake_get),
        patch(
            "undercurrent.cycle.runner.ssi_fingerprint",
            side_effect=lambda _b, ds: f"fp-{ds}-ssi",
        ),
        patch(
            "undercurrent.cycle.runner.ingest_fingerprint",
            side_effect=lambda _b, ds, **_k: f"fp-{ds}-ingest",
        ),
        patch(
            "undercurrent.cycle.runner.engine_fingerprint",
            return_value="fp-AFTER-CONFIG-BUMP",
        ),
        patch("undercurrent.bars.grid.read_conn_universe", return_value={"equities": []}),
        patch("undercurrent.cycle.runner.get_settings") as gs,
    ):
        gs.return_value.analytics_config = "configs/analytics.yaml"
        gs.return_value.market_rules_config = "configs/market_rules.yaml"
        conn = MagicMock()
        me.return_value.connect.return_value.__enter__.return_value = conn
        plan = plan_cycle(
            through=date(2026, 11, 18),
            from_date=date(2026, 11, 16),
            bronze_root=MagicMock(),
            force=False,
        )
    engine_decs = [dec for _d, s, dec, _fp in plan if s == "engine"]
    assert engine_decs == ["FINGERPRINT_CHANGED"] * 3
