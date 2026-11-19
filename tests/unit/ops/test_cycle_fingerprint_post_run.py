"""Engine fingerprint must be stored post-run (after upstream stages)."""

from __future__ import annotations

from datetime import date
from unittest.mock import MagicMock, patch

from undercurrent.cycle.runner import run_cycle


def test_run_cycle_stores_post_run_engine_fingerprint() -> None:
    """Pre-run silver differs from post-run; stored fp must be the post-run one."""
    d = date(2026, 11, 19)
    stored: dict[tuple[date, str], str] = {}
    call_n = {"ssi": 0, "ingest": 0, "engine": 0}

    def fake_fp(_conn, *, d, stage, bronze_root):  # noqa: ANN001, ARG001
        call_n[stage] += 1
        # 1st call = decision (pre); 2nd = post-run store
        return f"fp-{stage}-{'post' if call_n[stage] > 1 else 'pre'}"

    def fake_get(_conn, *, session_date, stage):  # noqa: ANN001
        fp = stored.get((session_date, stage))
        return {"input_fingerprint": fp} if fp else None

    def fake_upsert(
        _conn,
        *,
        session_date,
        stage,
        input_fingerprint,
        output_hashes,
        status,
        **_kw,
    ):  # noqa: ANN001, ARG001
        if status == "ok":
            stored[(session_date, stage)] = input_fingerprint

    with (
        patch("undercurrent.cycle.runner.make_engine") as me,
        patch("undercurrent.cycle.runner.get_stage_run", side_effect=fake_get),
        patch("undercurrent.cycle.runner.upsert_stage_run", side_effect=fake_upsert),
        patch("undercurrent.ops.stage_run.fail_running_stage_runs"),
        patch("undercurrent.cycle.runner._fingerprint_for", side_effect=fake_fp),
        patch("undercurrent.cycle.runner._run_ssi", return_value={}),
        patch("undercurrent.cycle.runner._run_ingest", return_value={"frames": 1}),
        patch("undercurrent.cycle.runner._run_engine", return_value={"bars_hash": "x"}),
        patch("undercurrent.ops.audit.write_audit"),
        patch("undercurrent.dq.report.write_report"),
    ):
        conn = MagicMock()
        eng = MagicMock()
        eng.begin.return_value.__enter__.return_value = conn
        eng.connect.return_value.__enter__.return_value = conn
        me.return_value = eng
        results = run_cycle(
            through=d,
            from_date=d,
            bronze_root=MagicMock(),
            force=False,
            dry_run=False,
        )

    assert [(s, dec) for _d, s, dec in results] == [
        ("ssi", "NEW"),
        ("ingest", "NEW"),
        ("engine", "NEW"),
    ]
    assert stored[(d, "engine")] == "fp-engine-post"
    assert stored[(d, "ingest")] == "fp-ingest-post"
    assert call_n["engine"] == 2  # decision + post-run


def test_dry_run_prints_all_dates_in_range(capsys) -> None:  # noqa: ANN001
    with (
        patch("undercurrent.cycle.runner.make_engine") as me,
        patch(
            "undercurrent.cycle.runner.get_stage_run",
            return_value={"input_fingerprint": "fp-x"},
        ),
        patch(
            "undercurrent.cycle.runner._fingerprint_for",
            return_value="fp-x",
        ),
        patch("undercurrent.ops.stage_run.fail_running_stage_runs"),
        patch("undercurrent.ops.audit.write_audit"),
    ):
        conn = MagicMock()
        eng = MagicMock()
        eng.begin.return_value.__enter__.return_value = conn
        eng.connect.return_value.__enter__.return_value = conn
        me.return_value = eng
        run_cycle(
            through=date(2026, 11, 19),
            from_date=date(2026, 11, 16),
            bronze_root=MagicMock(),
            dry_run=True,
        )
    out = capsys.readouterr().out
    for d in ("2026-11-16", "2026-11-17", "2026-11-18", "2026-11-19"):
        assert d in out
        for stage in ("ssi", "ingest", "engine"):
            assert f"{d} | {stage} |" in out
