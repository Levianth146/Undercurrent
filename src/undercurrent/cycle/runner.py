"""Incremental cycle: ssi → ingest → engine per date, fingerprint-gated."""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from undercurrent.common.settings import get_settings
from undercurrent.ops.fingerprints import (
    engine_fingerprint,
    ingest_fingerprint,
    ssi_fingerprint,
)
from undercurrent.ops.stage_run import get_stage_run, upsert_stage_run
from undercurrent.store.db import make_engine

Stage = Literal["ssi", "ingest", "engine"]
Decision = Literal["NEW", "FINGERPRINT_CHANGED", "CLEAN"]


def _daterange(start: date, end: date) -> list[date]:
    out: list[date] = []
    d = start
    while d <= end:
        out.append(d)
        d += timedelta(days=1)
    return out


def _decide(stored_fp: str | None, current_fp: str, *, force: bool) -> Decision:
    if force:
        return "FINGERPRINT_CHANGED" if stored_fp else "NEW"
    if stored_fp is None:
        return "NEW"
    if stored_fp.startswith("DIRTY:") or stored_fp != current_fp:
        return "FINGERPRINT_CHANGED"
    return "CLEAN"


def plan_cycle(
    *,
    through: date,
    from_date: date | None,
    bronze_root: Path,
    force: bool = False,
) -> list[tuple[date, Stage, Decision, str]]:
    """Return (date, stage, decision, fingerprint) in run order."""
    settings = get_settings()
    start = from_date or through
    dates = _daterange(start, through)
    eng = make_engine()
    analytics = Path(settings.analytics_config)
    market_rules = Path(settings.market_rules_config)
    plan: list[tuple[date, Stage, Decision, str]] = []
    # Dirtiness propagates forward through ledger_state_hash: once an engine
    # stage is dirty, later dates' engine fingerprints typically change too
    # because opening ledger depends on prior fills. We still compute each fp.
    with eng.connect() as conn:
        for d in dates:
            ds = d.isoformat()
            # ssi
            ssi_fp = ssi_fingerprint(bronze_root, ds)
            row = get_stage_run(conn, session_date=d, stage="ssi")
            ssi_dec = _decide(
                row["input_fingerprint"] if row else None, ssi_fp, force=force
            )
            plan.append((d, "ssi", ssi_dec, ssi_fp))
            # ingest
            ing_fp = ingest_fingerprint(bronze_root, ds, provider="all")
            row = get_stage_run(conn, session_date=d, stage="ingest")
            plan.append(
                (
                    d,
                    "ingest",
                    _decide(row["input_fingerprint"] if row else None, ing_fp, force=force),
                    ing_fp,
                )
            )
            # engine
            from undercurrent.bars.grid import read_conn_universe

            detail = read_conn_universe(bronze_root, ds)
            eqs = [str(x).upper() for x in (detail or {}).get("equities") or []]
            eng_fp = engine_fingerprint(
                conn,
                session_date=d,
                bronze_root=bronze_root,
                analytics_path=analytics,
                market_rules_path=market_rules,
                equity_symbols=eqs,
            )
            row = get_stage_run(conn, session_date=d, stage="engine")
            plan.append(
                (
                    d,
                    "engine",
                    _decide(row["input_fingerprint"] if row else None, eng_fp, force=force),
                    eng_fp,
                )
            )
    return plan


def _run_ssi(session_date: str, bronze_root: Path) -> dict[str, Any]:
    # SSI stage is a no-op placeholder when bronze SSI files already present
    # (collector/backfill is out of band). Fingerprint still tracked.
    n = len(list((bronze_root / session_date / "SSI").glob("*"))) if (
        bronze_root / session_date / "SSI"
    ).is_dir() else 0
    return {"ssi_files": n}


def _run_ingest(session_date: str, bronze_root: Path) -> dict[str, Any]:
    from undercurrent.store.ingest import run_ingest

    code, state, _issues, _timer = run_ingest(
        session_date=session_date,
        bronze_root=bronze_root,
        provider="all",
        dry_run=False,
        write_cache=True,
    )
    if code != 0:
        raise RuntimeError(f"ingest failed code={code}")
    return {
        "frames": state.frames_seen,
        "silver_written": state.silver_written,
        "peak_rss_mb": state.peak_rss_mb,
    }


def _run_engine(session_date: str, bronze_root: Path) -> dict[str, Any]:
    import io
    from contextlib import redirect_stderr, redirect_stdout

    from undercurrent.engine.main import main as engine_main

    buf = io.StringIO()
    err = io.StringIO()
    with redirect_stdout(buf), redirect_stderr(err):
        try:
            engine_main(
                [
                    "--date",
                    session_date,
                    "--mode",
                    "REPLAY",
                    "--bronze-root",
                    str(bronze_root),
                ]
            )
        except SystemExit as e:
            if int(e.code or 0) not in (0, None):
                raise RuntimeError(f"engine exit {e.code}: {err.getvalue()[-500:]}") from e
    out = buf.getvalue()
    hashes: dict[str, str] = {}
    for key in (
        "bars_hash",
        "metrics_alerts_hash",
        "book_events_alerts_hash",
        "bronze_neo_fp",
        "config_hash",
    ):
        for line in out.splitlines():
            if f"{key}=" in line:
                for part in line.split():
                    if part.startswith(f"{key}="):
                        hashes[key] = part.split("=", 1)[1]
    return hashes


def run_cycle(
    *,
    through: date,
    from_date: date | None,
    bronze_root: Path,
    force: bool = False,
    dry_run: bool = False,
) -> list[tuple[date, Stage, Decision]]:
    from undercurrent.ops.audit import write_audit
    from undercurrent.ops.stage_run import fail_running_stage_runs

    plan = plan_cycle(
        through=through, from_date=from_date, bronze_root=bronze_root, force=force
    )
    results: list[tuple[date, Stage, Decision]] = []
    eng = make_engine()
    with eng.begin() as conn:
        fail_running_stage_runs(conn)
    for d, stage, decision, fp in plan:
        results.append((d, stage, decision))
        line = f"{d.isoformat()} | {stage} | {decision}"
        print(line)
        if dry_run or decision == "CLEAN":
            continue
        started = datetime.now(UTC)
        with eng.begin() as conn:
            upsert_stage_run(
                conn,
                session_date=d,
                stage=stage,
                input_fingerprint=fp,
                output_hashes={},
                status="running",
                started_at=started,
                finished_at=None,
            )
        try:
            if stage == "ssi":
                out = _run_ssi(d.isoformat(), bronze_root)
            elif stage == "ingest":
                out = _run_ingest(d.isoformat(), bronze_root)
            else:
                out = _run_engine(d.isoformat(), bronze_root)
            finished = datetime.now(UTC)
            with eng.begin() as conn:
                upsert_stage_run(
                    conn,
                    session_date=d,
                    stage=stage,
                    input_fingerprint=fp,
                    output_hashes=out,
                    status="ok",
                    started_at=started,
                    finished_at=finished,
                )
        except Exception as exc:  # noqa: BLE001
            finished = datetime.now(UTC)
            with eng.begin() as conn:
                upsert_stage_run(
                    conn,
                    session_date=d,
                    stage=stage,
                    input_fingerprint=fp,
                    output_hashes={"error": str(exc)},
                    status="error",
                    started_at=started,
                    finished_at=finished,
                )
            print(f"ERROR {d} {stage}: {exc}", file=sys.stderr)
            raise
    # One CYCLE_RUN audit per invocation (ran vs skipped)
    try:
        with eng.begin() as conn:
            write_audit(
                conn,
                action="CYCLE_RUN",
                entity="cycle",
                entity_id=f"{(from_date or through).isoformat()}..{through.isoformat()}",
                after_state={
                    "dry_run": dry_run,
                    "force": force,
                    "stages": [
                        {
                            "date": d.isoformat(),
                            "stage": stage,
                            "decision": decision,
                        }
                        for d, stage, decision in results
                    ],
                },
            )
    except Exception as exc:  # noqa: BLE001
        print(f"cycle_audit warning: {exc}", file=sys.stderr)
    return results


def dirty_hint_message(*, from_date: date, latest: date | None = None) -> str:
    end = latest or from_date
    return (
        f"dirty from {from_date.isoformat()}; "
        f"run: python -m undercurrent.cycle --through {end.isoformat()}"
    )


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="undercurrent-cycle")
    p.add_argument("--through", required=True, help="YYYY-MM-DD inclusive end")
    p.add_argument("--from", dest="from_date", default=None, help="YYYY-MM-DD start")
    p.add_argument("--force", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--bronze-root", default=None)
    args = p.parse_args(argv)
    settings = get_settings()
    root = Path(args.bronze_root) if args.bronze_root else Path(settings.bronze_dir)
    through = date.fromisoformat(args.through)
    from_d = date.fromisoformat(args.from_date) if args.from_date else None
    run_cycle(
        through=through,
        from_date=from_d,
        bronze_root=root,
        force=bool(args.force),
        dry_run=bool(args.dry_run),
    )
    return 0
