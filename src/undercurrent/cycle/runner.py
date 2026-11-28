"""Incremental cycle: ssi → ingest → engine per date, fingerprint-gated."""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from undercurrent.collector.ssi_rebase import pending_symbols
from undercurrent.common.sentry_setup import capture_ops_failure, init_sentry
from undercurrent.common.settings import get_settings
from undercurrent.ops.fingerprints import (
    engine_fingerprint,
    ingest_fingerprint,
    ssi_fingerprint,
)
from undercurrent.ops.stage_run import get_stage_run, upsert_stage_run
from undercurrent.store.db import make_engine

Stage = Literal["ssi", "ingest", "engine"]
Decision = Literal["NEW", "FINGERPRINT_CHANGED", "CLEAN", "FAILED"]
_STAGES: tuple[Stage, ...] = ("ssi", "ingest", "engine")


def _daterange(start: date, end: date) -> list[date]:
    out: list[date] = []
    d = start
    while d <= end:
        out.append(d)
        d += timedelta(days=1)
    return out


def _trading_dates(
    start: date, end: date, *, bronze_root: Path
) -> tuple[list[date], list[date]]:
    """Split [start, end] into trading days vs non-trading dates in range.

    Non-trading dates (weekends/holidays) are never staged. Always listed as
    SKIPPED_NON_TRADING (including holidays with no bronze — e.g. 2026-11-24).
    """
    from undercurrent.market_rules import is_trading_day

    del bronze_root  # reserved for callers; skip list is calendar-based
    trading: list[date] = []
    skipped: list[date] = []
    for d in _daterange(start, end):
        if is_trading_day(d):
            trading.append(d)
        else:
            skipped.append(d)
    return trading, skipped


def _decide(
    stored_fp: str | None,
    current_fp: str,
    *,
    force: bool,
    status: str | None = None,
) -> Decision:
    """Fingerprint gate. Non-ok ``status`` is never CLEAN (crash / dirty / skip)."""
    if force:
        return "FINGERPRINT_CHANGED" if stored_fp else "NEW"
    if stored_fp is None:
        return "NEW"
    if status is not None and status != "ok":
        return "FAILED"
    if stored_fp.startswith("DIRTY:") or stored_fp != current_fp:
        return "FINGERPRINT_CHANGED"
    return "CLEAN"


def _default_from_date(through: date, bronze_root: Path) -> date:
    """Earliest tracked/bronze date ≤ through (so dry-run prints the full history)."""
    candidates: list[date] = []
    try:
        eng = make_engine()
        with eng.connect() as conn:
            from sqlalchemy import text

            row = conn.execute(
                text("SELECT MIN(session_date) FROM ops.stage_run WHERE session_date <= :t"),
                {"t": through},
            ).scalar()
            if row is not None:
                candidates.append(row if isinstance(row, date) else date.fromisoformat(str(row)))
    except Exception:  # noqa: BLE001
        pass
    if bronze_root.is_dir():
        for p in bronze_root.iterdir():
            if p.is_dir():
                try:
                    d = date.fromisoformat(p.name)
                except ValueError:
                    continue
                if d <= through:
                    candidates.append(d)
    return min(candidates) if candidates else through


def _engine_fp(conn: Any, *, d: date, bronze_root: Path) -> str:
    from undercurrent.bars.grid import read_conn_universe

    settings = get_settings()
    analytics = Path(settings.analytics_config)
    market_rules = Path(settings.market_rules_config)
    detail = read_conn_universe(bronze_root, d.isoformat())
    eqs = [str(x).upper() for x in (detail or {}).get("equities") or []]
    return engine_fingerprint(
        conn,
        session_date=d,
        bronze_root=bronze_root,
        analytics_path=analytics,
        market_rules_path=market_rules,
        equity_symbols=eqs,
    )


def _fingerprint_for(
    conn: Any, *, d: date, stage: Stage, bronze_root: Path
) -> str:
    ds = d.isoformat()
    if stage == "ssi":
        return ssi_fingerprint(bronze_root, ds)
    if stage == "ingest":
        return ingest_fingerprint(bronze_root, ds, provider="all")
    return _engine_fp(conn, d=d, bronze_root=bronze_root)


def plan_cycle(
    *,
    through: date,
    from_date: date | None,
    bronze_root: Path,
    force: bool = False,
) -> list[tuple[date, Stage, Decision, str]]:
    """Return (date, stage, decision, fingerprint) in run order.

    Engine fingerprints are computed only after earlier stages in the plan for
    that date (caller must recompute post-run when executing).
    """
    start = from_date or _default_from_date(through, bronze_root)
    dates, skipped = _trading_dates(start, through, bronze_root=bronze_root)
    for d in skipped:
        print(f"{d.isoformat()} | SKIPPED_NON_TRADING")
    eng = make_engine()
    plan: list[tuple[date, Stage, Decision, str]] = []
    with eng.connect() as conn:
        for d in dates:
            for stage in _STAGES:
                fp = _fingerprint_for(conn, d=d, stage=stage, bronze_root=bronze_root)
                row = get_stage_run(conn, session_date=d, stage=stage)
                plan.append(
                    (
                        d,
                        stage,
                        _decide(
                            row["input_fingerprint"] if row else None,
                            fp,
                            force=force,
                            status=str(row["status"]) if row and row.get("status") else None,
                        ),
                        fp,
                    )
                )
    return plan


def _run_ssi(session_date: str, bronze_root: Path) -> dict[str, Any]:
    # SSI stage is a no-op placeholder when bronze SSI files already present
    # (collector/backfill is out of band). Fingerprint still tracked.
    n = (
        len(list((bronze_root / session_date / "SSI").glob("*")))
        if (bronze_root / session_date / "SSI").is_dir()
        else 0
    )
    return {"ssi_files": n}


def _run_ingest(session_date: str, bronze_root: Path, *, profile: bool = False) -> dict[str, Any]:
    from undercurrent.store.ingest import run_ingest

    code, state, _issues, timer = run_ingest(
        session_date=session_date,
        bronze_root=bronze_root,
        provider="all",
        dry_run=False,
        write_cache=True,
        profile=profile,
    )
    if code != 0:
        raise RuntimeError(f"ingest failed code={code}")
    out: dict[str, Any] = {
        "frames": state.frames_seen,
        "silver_written": state.silver_written,
        "peak_rss_mb": state.peak_rss_mb,
        "malformed_decode": state.malformed_decode,
        "stale_regress": state.stale_regress,
        "suppressed_identical": state.suppressed_identical,
    }
    if profile and timer.enabled:
        out["profile"] = {k: round(v, 3) for k, v in timer.stages.items()}
    return out


def _run_engine(
    session_date: str, bronze_root: Path, *, profile: bool = False
) -> dict[str, Any]:
    import io
    from contextlib import redirect_stderr, redirect_stdout

    from undercurrent.engine.main import main as engine_main

    buf = io.StringIO()
    err = io.StringIO()
    argv = [
        "--date",
        session_date,
        "--mode",
        "REPLAY",
        "--bronze-root",
        str(bronze_root),
    ]
    if profile:
        argv.append("--profile")
    rc = 0
    with redirect_stdout(buf), redirect_stderr(err):
        try:
            engine_main(argv)  # always raises SystemExit(run_engine(...))
        except SystemExit as e:
            rc = int(e.code or 0)
    out = buf.getvalue()
    if rc != 0:
        # 2 = bars unavailable, 3 = bronze missing, 4/5 = db/live checks, 6 = fatal.
        tail = (err.getvalue() or out)[-500:]
        raise RuntimeError(f"engine exit {rc}: {tail}")
    # Always show engine stdout when profiling (cycle otherwise swallows it).
    if profile:
        print(out, end="")
        if err.getvalue():
            print(err.getvalue(), end="", file=sys.stderr)
    hashes: dict[str, str] = {}
    for key in (
        "bars_hash",
        "metrics_alerts_hash",
        "book_events_alerts_hash",
        "bronze_neo_fp",
        "config_hash",
        "run_id",
        "bar_reuse",
        "modules",
        "hash_scheme",
        "bars_logic",
    ):
        for line in out.splitlines():
            if f"{key}=" in line:
                for part in line.split():
                    if part.startswith(f"{key}="):
                        hashes[key] = part.split("=", 1)[1]
    for line in out.splitlines():
        if line.startswith("profile_engine "):
            hashes["profile_line"] = line
    return hashes


def run_cycle(
    *,
    through: date,
    from_date: date | None,
    bronze_root: Path,
    force: bool = False,
    dry_run: bool = False,
    profile: bool = False,
) -> list[tuple[date, Stage, Decision]]:
    """Execute (or dry-run) the cycle.

    Fingerprints for each stage are computed at decision time. After a successful
    run the fingerprint is **recomputed** and that post-run value is what we
    store — so a following dry-run is CLEAN. Engine fps are only computed after
    ssi/ingest for that date have finished (sequential per-date loop).
    """
    from undercurrent.ops.audit import write_audit
    from undercurrent.ops.stage_run import fail_running_stage_runs

    start = from_date or _default_from_date(through, bronze_root)
    dates, skipped = _trading_dates(start, through, bronze_root=bronze_root)
    for d in skipped:
        print(f"{d.isoformat()} | SKIPPED_NON_TRADING")
    results: list[tuple[date, Stage, Decision]] = []
    eng = make_engine()
    with eng.begin() as conn:
        fail_running_stage_runs(conn)

    def _execute(d: date, stage: Stage) -> None:
        with eng.connect() as conn:
            fp = _fingerprint_for(conn, d=d, stage=stage, bronze_root=bronze_root)
            row = get_stage_run(conn, session_date=d, stage=stage)
            decision = _decide(
                row["input_fingerprint"] if row else None,
                fp,
                force=force,
                status=str(row["status"]) if row and row.get("status") else None,
            )
        results.append((d, stage, decision))
        print(f"{d.isoformat()} | {stage} | {decision}")
        if dry_run or decision == "CLEAN":
            return
        # FAILED / NEW / FINGERPRINT_CHANGED all re-execute.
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
                out = _run_ingest(d.isoformat(), bronze_root, profile=profile)
                # Same DQ report path as standalone ingest → dq-report
                try:
                    from undercurrent.dq.report import write_report

                    write_report(d.isoformat())
                except Exception as dq_exc:  # noqa: BLE001
                    print(f"dq_report warning: {dq_exc}", file=sys.stderr)
            else:
                out = _run_engine(d.isoformat(), bronze_root, profile=profile)
                out["inputs"] = _engine_inputs(d=d, bronze_root=bronze_root, out=out)
            finished = datetime.now(UTC)
            # Recompute AFTER upstream+this stage so dry-run matches stored fp.
            with eng.begin() as conn:
                fp_after = _fingerprint_for(conn, d=d, stage=stage, bronze_root=bronze_root)
                upsert_stage_run(
                    conn,
                    session_date=d,
                    stage=stage,
                    input_fingerprint=fp_after,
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
            capture_ops_failure(
                "cycle_stage_failed",
                exc=exc,
                fingerprint=["cycle", stage, d.isoformat()],
                stage=stage,
                session_date=d.isoformat(),
            )
            raise

    for d in dates:
        for stage in _STAGES:
            _execute(d, stage)

    # A later stage of this cycle may dirty an engine row that already finished
    # (ingest of D+1 upserts SSI daily bars for D-1 → mark_engine_dirty_from(D)).
    # Re-run those dates now instead of exiting 0 with status=skipped left behind.
    if not dry_run:
        for _pass in range(_MAX_DIRTY_PASSES):
            dirty = _dirty_engine_dates(eng, dates)
            if not dirty:
                break
            for d in dirty:
                print(f"{d.isoformat()} | engine | DIRTIED_DURING_CYCLE → re-run")
                _execute(d, "engine")

    try:
        with eng.begin() as conn:
            write_audit(
                conn,
                action="CYCLE_RUN",
                entity="cycle",
                entity_id=f"{start.isoformat()}..{through.isoformat()}",
                after_state={
                    "dry_run": dry_run,
                    "force": force,
                    "profile": profile,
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


_MAX_DIRTY_PASSES = 2


def _dirty_engine_dates(eng: Any, dates: list[date]) -> list[date]:
    """Engine rows in ``dates`` marked DIRTY (status=skipped) after they ran."""
    out: list[date] = []
    with eng.connect() as conn:
        for d in dates:
            row = get_stage_run(conn, session_date=d, stage="engine")
            if row and str(row.get("input_fingerprint") or "").startswith("DIRTY:"):
                out.append(d)
    return out


def rebase_problems(bronze_root: Path) -> list[str]:
    """SSI price-history rebases not yet applied (CORPORATE_ACTION_REBASE pending)."""
    return [
        f"ssi_rebase_pending {symbol}: {info.get('failure') or 'full history not fetched'}"
        for symbol, info in sorted(pending_symbols(bronze_root).items())
    ]


def post_cycle_problems(dates: list[date], *, bronze_root: Path | None = None) -> list[str]:
    """Every stage_run in ``dates`` that is not status=ok with a clean fingerprint,
    plus any pending SSI rebase under ``bronze_root``."""
    probs: list[str] = [] if bronze_root is None else rebase_problems(bronze_root)
    eng = make_engine()
    with eng.connect() as conn:
        for d in sorted(set(dates)):
            for stage in _STAGES:
                row = get_stage_run(conn, session_date=d, stage=stage)
                if row is None:
                    probs.append(f"{d.isoformat()} {stage} missing")
                    continue
                st = str(row.get("status") or "")
                fp = str(row.get("input_fingerprint") or "")
                if st != "ok" or fp.startswith("DIRTY:"):
                    probs.append(
                        f"{d.isoformat()} {stage} {st}"
                        + (" (DIRTY)" if fp.startswith("DIRTY:") else "")
                    )
    return probs


def _engine_inputs(*, d: date, bronze_root: Path, out: dict[str, Any]) -> dict[str, Any]:
    """Per-day engine input block (stored in stage_run; mirrored in hashes_lock.json)."""
    from undercurrent.ops.fingerprints import engine_input_block

    try:
        eng = make_engine()
        with eng.connect() as conn:
            return engine_input_block(
                conn,
                session_date=d,
                bronze_root=bronze_root,
                bronze_neo_fp=str(out.get("bronze_neo_fp") or ""),
                config_hash=str(out.get("config_hash") or ""),
            )
    except Exception as exc:  # noqa: BLE001 — attribution only; lock candidate refuses it
        print(f"engine_inputs warning {d}: {exc}", file=sys.stderr)
        return {"error": str(exc)}


def dirty_hint_message(*, from_date: date, latest: date | None = None) -> str:
    end = latest or from_date
    return (
        f"dirty from {from_date.isoformat()}; "
        f"run: python -m undercurrent.cycle --through {end.isoformat()}"
    )


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="undercurrent-cycle")
    p.add_argument("--through", required=True, help="YYYY-MM-DD inclusive end")
    p.add_argument(
        "--from",
        dest="from_date",
        default=None,
        help="YYYY-MM-DD start (default: earliest stage_run/bronze ≤ through)",
    )
    p.add_argument("--force", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--profile", action="store_true", help="Pass --profile to ingest/engine")
    p.add_argument("--bronze-root", default=None)
    args = p.parse_args(argv)
    settings = get_settings()
    init_sentry(
        dsn=settings.sentry_dsn_cycle,
        server_name="cycle-dev" if settings.sentry_environment == "dev" else "cycle-ec2",
        environment=settings.sentry_environment,
        settings=settings,
    )
    root = Path(args.bronze_root) if args.bronze_root else Path(settings.bronze_dir)
    through = date.fromisoformat(args.through)
    from_d = date.fromisoformat(args.from_date) if args.from_date else None
    try:
        results = run_cycle(
            through=through,
            from_date=from_d,
            bronze_root=root,
            force=bool(args.force),
            dry_run=bool(args.dry_run),
            profile=bool(args.profile),
        )
    except Exception as exc:  # noqa: BLE001 — stage already recorded status=error
        print(f"CYCLE FAILED: {exc}", file=sys.stderr)
        return 1
    if args.dry_run:
        pending = rebase_problems(root)
        for msg in pending:
            print(f"CYCLE NOT CLEAN: {msg}", file=sys.stderr)
        return 1 if pending or any(dec == "FAILED" for _d, _s, dec in results) else 0
    problems = post_cycle_problems([d for d, _s, _dec in results], bronze_root=root)
    for msg in problems:
        print(f"CYCLE NOT CLEAN: {msg}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
