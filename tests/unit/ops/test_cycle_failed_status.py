"""Dry-run must report FAILED (not CLEAN) when stage_run.status ≠ ok."""

from __future__ import annotations

from datetime import date
from unittest.mock import MagicMock, patch

from undercurrent.cycle.runner import _decide, main, run_cycle


def test_decide_error_status_is_failed_even_when_fp_matches() -> None:
    assert _decide("fp1", "fp1", force=False, status="ok") == "CLEAN"
    assert _decide("fp1", "fp1", force=False, status="error") == "FAILED"
    assert _decide("fp1", "fp1", force=False, status="running") == "FAILED"
    assert _decide("fp1", "fp1", force=False, status="skipped") == "FAILED"
    # force still wins
    assert _decide("fp1", "fp1", force=True, status="error") == "FINGERPRINT_CHANGED"


def test_dry_run_prints_failed_and_exits_nonzero(capsys) -> None:  # noqa: ANN001
    d = date(2026, 11, 18)

    def fake_get(_conn, *, session_date, stage):  # noqa: ANN001
        st = "error" if stage == "engine" else "ok"
        return {
            "input_fingerprint": f"fp-{session_date}-{stage}",
            "status": st,
            "output_hashes": {"error": "marked_failed_after_crash"},
        }

    with (
        patch("undercurrent.cycle.runner.make_engine") as me,
        patch("undercurrent.cycle.runner.get_stage_run", side_effect=fake_get),
        patch(
            "undercurrent.cycle.runner._fingerprint_for",
            side_effect=lambda _c, *, d, stage, bronze_root: (  # noqa: ARG005
                f"fp-{d}-{stage}"
            ),
        ),
        patch("undercurrent.ops.stage_run.fail_running_stage_runs"),
        patch("undercurrent.ops.audit.write_audit"),
        patch(
            "undercurrent.cycle.runner._trading_dates",
            return_value=([d], []),
        ),
        patch("undercurrent.cycle.runner._default_from_date", return_value=d),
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
            dry_run=True,
        )

    out = capsys.readouterr().out
    assert "2026-11-18 | engine | FAILED" in out
    assert "CLEAN" in out  # ssi/ingest still CLEAN
    assert ("engine", "FAILED") in [(s, dec) for _d, s, dec in results]

    with (
        patch("undercurrent.cycle.runner.make_engine") as me,
        patch("undercurrent.cycle.runner.get_stage_run", side_effect=fake_get),
        patch(
            "undercurrent.cycle.runner._fingerprint_for",
            side_effect=lambda _c, *, d, stage, bronze_root: f"fp-{d}-{stage}",  # noqa: ARG005
        ),
        patch("undercurrent.ops.stage_run.fail_running_stage_runs"),
        patch("undercurrent.ops.audit.write_audit"),
        patch(
            "undercurrent.cycle.runner._trading_dates",
            return_value=([d], []),
        ),
        patch("undercurrent.cycle.runner._default_from_date", return_value=d),
        patch("undercurrent.cycle.runner.get_settings") as gs,
    ):
        gs.return_value.bronze_dir = "bronze"
        conn = MagicMock()
        eng = MagicMock()
        eng.begin.return_value.__enter__.return_value = conn
        eng.connect.return_value.__enter__.return_value = conn
        me.return_value = eng
        code = main(["--through", "2026-11-18", "--from", "2026-11-18", "--dry-run"])
    assert code != 0


def test_non_dry_reruns_failed_status_stage() -> None:
    """status=error with matching fp must re-execute (not skip as CLEAN)."""
    d = date(2026, 11, 18)
    ran: list[str] = []

    def fake_get(_conn, *, session_date, stage):  # noqa: ANN001
        return {
            "input_fingerprint": f"fp-{session_date}-{stage}",
            "status": "error" if stage == "engine" else "ok",
        }

    def fake_fp(_conn, *, d, stage, bronze_root):  # noqa: ANN001, ARG001
        return f"fp-{d}-{stage}"

    with (
        patch("undercurrent.cycle.runner.make_engine") as me,
        patch("undercurrent.cycle.runner.get_stage_run", side_effect=fake_get),
        patch("undercurrent.cycle.runner.upsert_stage_run"),
        patch("undercurrent.ops.stage_run.fail_running_stage_runs"),
        patch("undercurrent.cycle.runner._fingerprint_for", side_effect=fake_fp),
        patch(
            "undercurrent.cycle.runner._run_ssi",
            side_effect=lambda *a, **k: ran.append("ssi") or {},
        ),
        patch(
            "undercurrent.cycle.runner._run_ingest",
            side_effect=lambda *a, **k: ran.append("ingest") or {},
        ),
        patch(
            "undercurrent.cycle.runner._run_engine",
            side_effect=lambda *a, **k: ran.append("engine") or {"bars_hash": "x"},
        ),
        patch("undercurrent.ops.audit.write_audit"),
        patch("undercurrent.dq.report.write_report"),
        patch(
            "undercurrent.cycle.runner._trading_dates",
            return_value=([d], []),
        ),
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
            dry_run=False,
        )

    assert ran == ["engine"]  # ssi/ingest CLEAN; engine FAILED → re-run
    assert ("engine", "FAILED") in [(s, dec) for _d, s, dec in results]
