"""Cycle must surface engine failures and re-run dates dirtied during the same cycle.

Regression for 2026-11-26: ingest of D+1 marked D's finished engine row DIRTY/skipped
(SSI daily bars for D-1 rewritten) and the cycle still exited 0.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from undercurrent.cycle import runner
from undercurrent.cycle.runner import main, run_cycle


def _fake_engine() -> MagicMock:
    conn = MagicMock()
    eng = MagicMock()
    eng.begin.return_value.__enter__.return_value = conn
    eng.connect.return_value.__enter__.return_value = conn
    return eng


def test_run_engine_raises_on_nonzero_return_code() -> None:
    def fake_main(argv: list[str]) -> None:  # noqa: ARG001
        print("bars unavailable for reuse; rebuild required")
        raise SystemExit(2)  # engine.main.main always exits via SystemExit

    with (
        patch("undercurrent.engine.main.main", side_effect=fake_main),
        pytest.raises(RuntimeError, match="engine exit 2"),
    ):
        runner._run_engine("2026-11-18", Path("bronze"))


def test_run_engine_parses_provenance_on_success() -> None:
    def fake_main(argv: list[str]) -> None:  # noqa: ARG001
        print(
            "bronze_neo_fp=sha256:aa config_hash=cfg1 bar_reuse=0 "
            "modules=A,B,bars,sim hash_scheme=2"
        )
        print("engine mode=REPLAY run_id=R1 bars_hash=sha256:bb")
        print("module_a metrics=1 alerts=0 metrics_alerts_hash=cc")
        print("module_b metrics=1 events=0 alerts=0 book_events_alerts_hash=dd")
        raise SystemExit(0)

    with patch("undercurrent.engine.main.main", side_effect=fake_main):
        out = runner._run_engine("2026-11-18", Path("bronze"))
    assert out["bars_hash"] == "sha256:bb"
    assert out["metrics_alerts_hash"] == "cc"
    assert out["book_events_alerts_hash"] == "dd"
    assert out["bar_reuse"] == "0"
    assert out["modules"] == "A,B,bars,sim"
    assert out["hash_scheme"] == "2"


def _stateful_cycle(
    d18: date, d19: date, ran: list[tuple[date, str]]
) -> tuple[dict[tuple[date, str], dict[str, Any]], Any, Any, Any]:
    """stage_run table in a dict; ingest of d19 dirties d18's engine row (as on 26/11)."""
    rows: dict[tuple[date, str], dict[str, Any]] = {
        (d, s): {"input_fingerprint": f"old-{d}-{s}", "status": "ok"}
        for d in (d18, d19)
        for s in ("ssi", "ingest", "engine")
    }

    def fake_get(_conn: Any, *, session_date: date, stage: str) -> dict[str, Any] | None:
        return rows.get((session_date, stage))

    def fake_upsert(_conn: Any, **kw: Any) -> None:
        rows[(kw["session_date"], kw["stage"])] = {
            "input_fingerprint": kw["input_fingerprint"],
            "status": kw["status"],
        }

    def fake_ingest(ds: str, *_a: Any, **_k: Any) -> dict[str, Any]:
        d = date.fromisoformat(ds)
        ran.append((d, "ingest"))
        if d == d19:  # SSI daily bars for d18-1 rewritten → mark_engine_dirty_from(d18)
            for dd in (d18, d19):
                r = rows[(dd, "engine")]
                r["input_fingerprint"] = "DIRTY:" + r["input_fingerprint"]
                r["status"] = "skipped"
        return {}

    def fake_engine(ds: str, *_a: Any, **_k: Any) -> dict[str, Any]:
        ran.append((date.fromisoformat(ds), "engine"))
        return {"bars_hash": "x"}

    return rows, fake_get, fake_upsert, (fake_ingest, fake_engine)


def test_cycle_reruns_engine_dirtied_by_later_ingest() -> None:
    d18, d19 = date(2026, 11, 18), date(2026, 11, 19)
    ran: list[tuple[date, str]] = []
    rows, fake_get, fake_upsert, (fake_ingest, fake_engine) = _stateful_cycle(d18, d19, ran)

    with (
        patch("undercurrent.cycle.runner.make_engine", return_value=_fake_engine()),
        patch("undercurrent.cycle.runner.get_stage_run", side_effect=fake_get),
        patch("undercurrent.cycle.runner.upsert_stage_run", side_effect=fake_upsert),
        patch("undercurrent.ops.stage_run.fail_running_stage_runs"),
        patch(
            "undercurrent.cycle.runner._fingerprint_for",
            side_effect=lambda _c, *, d, stage, bronze_root: f"new-{d}-{stage}",  # noqa: ARG005
        ),
        patch("undercurrent.cycle.runner._run_ssi", return_value={}),
        patch("undercurrent.cycle.runner._run_ingest", side_effect=fake_ingest),
        patch("undercurrent.cycle.runner._run_engine", side_effect=fake_engine),
        patch("undercurrent.ops.audit.write_audit"),
        patch("undercurrent.dq.report.write_report"),
        patch("undercurrent.cycle.runner._trading_dates", return_value=([d18, d19], [])),
    ):
        results = run_cycle(through=d19, from_date=d18, bronze_root=MagicMock())

    assert ran == [
        (d18, "ingest"),
        (d18, "engine"),
        (d19, "ingest"),  # dirties d18 engine (already finished)
        (d19, "engine"),
        (d18, "engine"),  # dirty re-run pass
    ]
    assert rows[(d18, "engine")]["status"] == "ok"
    assert not rows[(d18, "engine")]["input_fingerprint"].startswith("DIRTY:")
    assert (d18, "engine", "FAILED") in results


def test_post_cycle_problems_flags_non_ok_and_dirty() -> None:
    d = date(2026, 11, 18)
    table = {
        "ssi": {"input_fingerprint": "a", "status": "ok"},
        "ingest": {"input_fingerprint": "b", "status": "error"},
        "engine": {"input_fingerprint": "DIRTY:c", "status": "skipped"},
    }
    with (
        patch("undercurrent.cycle.runner.make_engine", return_value=_fake_engine()),
        patch(
            "undercurrent.cycle.runner.get_stage_run",
            side_effect=lambda _c, *, session_date, stage: table[stage],  # noqa: ARG005
        ),
    ):
        probs = runner.post_cycle_problems([d])
    assert any("ingest" in p and "error" in p for p in probs)
    assert any("engine" in p and "skipped" in p for p in probs)
    assert not any(" ssi " in f" {p} " for p in probs)


def _main_patches(d: date, *, problems: list[str], raise_exc: bool = False) -> list[Any]:
    def fake_run_cycle(**_kw: Any) -> list[tuple[date, str, str]]:
        if raise_exc:
            raise RuntimeError("engine exit 2: boom")
        return [(d, "engine", "FAILED")]

    gs = MagicMock()
    gs.return_value.bronze_dir = "bronze"
    gs.return_value.sentry_environment = "dev"
    return [
        patch("undercurrent.cycle.runner.run_cycle", side_effect=fake_run_cycle),
        patch("undercurrent.cycle.runner.post_cycle_problems", return_value=problems),
        patch("undercurrent.cycle.runner.get_settings", gs),
        patch("undercurrent.cycle.runner.init_sentry"),
    ]


def _run_main(patches: list[Any]) -> int:
    for p in patches:
        p.start()
    try:
        return main(["--through", "2026-11-18", "--from", "2026-11-18"])
    finally:
        for p in patches:
            p.stop()


def test_main_exits_nonzero_when_any_stage_not_ok_after_cycle(capsys) -> None:  # noqa: ANN001
    code = _run_main(_main_patches(date(2026, 11, 18), problems=["2026-11-18 engine skipped"]))
    assert code == 1
    assert "2026-11-18 engine skipped" in capsys.readouterr().err


def test_main_exits_nonzero_on_stage_exception() -> None:
    assert _run_main(_main_patches(date(2026, 11, 18), problems=[], raise_exc=True)) == 1


def test_main_exits_zero_when_all_ok() -> None:
    assert _run_main(_main_patches(date(2026, 11, 18), problems=[])) == 0
