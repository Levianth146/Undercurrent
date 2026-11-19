"""CLI: bronze → decode → map → DQ → silver upsert (thin wrapper of shared pipeline)."""

from __future__ import annotations

import argparse
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

from undercurrent.common.profile import StageTimer
from undercurrent.dq.state import IngestState
from undercurrent.dq.types import Issue
from undercurrent.store.pipeline import BATCH_SIZE, run_pipeline

__all__ = ["BATCH_SIZE", "main", "run_ingest"]


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="undercurrent-ingest")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--date", help="YYYY-MM-DD session date")
    g.add_argument("--dates", help="Comma-separated YYYY-MM-DD list")
    p.add_argument("--bronze-root", default=None)
    p.add_argument("--provider", default="all", choices=["neo", "ssi", "all", "NEO", "SSI"])
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--run-id", default=None)
    p.add_argument("--profile", action="store_true")
    p.add_argument(
        "--jobs",
        type=int,
        default=1,
        help="Parallel processes when --dates has multiple days (default 1 until RSS proven)",
    )
    p.add_argument(
        "--write-cache",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Write cache/accepted parquet after ingest (default: true)",
    )
    return p.parse_args(argv)


def run_ingest(
    *,
    session_date: str,
    bronze_root: Path,
    provider: str = "all",
    dry_run: bool = False,
    run_id: str | None = None,
    profile: bool = False,
    write_cache: bool = True,
) -> tuple[int, IngestState, list[Issue], StageTimer]:
    """F002 ingest = shared pipeline with bars disabled."""
    timer = StageTimer(enabled=profile)
    cache_writer = None
    tee_cache = (
        write_cache
        and not dry_run
        and provider.upper() in {"ALL", "NEO"}
    )
    if tee_cache:
        from undercurrent.store.accepted_cache import (
            AcceptedCacheWriter,
            is_cache_valid,
        )

        if is_cache_valid(bronze_root, session_date, provider="NEO"):
            tee_cache = False
        else:
            cache_writer = AcceptedCacheWriter(
                session_date, bronze_root=bronze_root, provider="NEO"
            )
    try:
        code, state, issues = run_pipeline(
            session_date=session_date,
            bronze_root=bronze_root,
            provider=provider,
            dry_run=dry_run,
            run_id=run_id,
            bars_enabled=False,
            cache_writer=cache_writer,
            profile=timer,
        )
    finally:
        if cache_writer is not None:
            try:
                # Row-group dump cost is attributed under accept; close flushes tail.
                path = cache_writer.close()
                if path is not None and timer.enabled:
                    timer.add("cache_write", 0.0)  # marker: teed in accept
            except Exception as exc:  # noqa: BLE001
                print(f"accepted_cache warning: {exc}", file=sys.stderr)
    if code == 0 and not dry_run:
        try:
            from undercurrent.ops.audit import write_audit
            from undercurrent.store.db import make_engine

            eng = make_engine()
            with eng.begin() as conn:
                write_audit(
                    conn,
                    action="INGEST",
                    entity="session_date",
                    entity_id=session_date,
                    after_state={
                        "provider": provider,
                        "frames": state.frames_seen,
                        "silver_written": state.silver_written,
                        "peak_rss_mb": state.peak_rss_mb,
                    },
                )
        except Exception as exc:  # noqa: BLE001
            print(f"ingest_audit warning: {exc}", file=sys.stderr)
    return code, state, issues, timer


def _issue_counts(issues: list[Issue]) -> dict[str, int]:
    out: dict[str, int] = {}
    for i in issues:
        out[i.issue_type] = out.get(i.issue_type, 0) + 1
    return out


def _ingest_one(payload: dict[str, object]) -> dict[str, object]:
    """Process-pool worker entry (must be top-level picklable)."""
    root = Path(str(payload["bronze_root"]))
    code, state, issues, timer = run_ingest(
        session_date=str(payload["date"]),
        bronze_root=root,
        provider=str(payload["provider"]),
        dry_run=bool(payload["dry_run"]),
        run_id=str(payload["run_id"]) if payload.get("run_id") else None,
        profile=bool(payload.get("profile")),
        write_cache=bool(payload.get("write_cache", True)),
    )
    return {
        "date": payload["date"],
        "code": code,
        "frames": state.frames_seen,
        "malformed": state.malformed_decode,
        "regress": state.stale_regress,
        "suppressed": state.suppressed_identical,
        "issues": len(issues),
        "oi_non_null": state.oi_non_null,
        "peak_rss_mb": state.peak_rss_mb,
        "issue_counts": _issue_counts(issues),
        "profile": timer.summary_line() if timer.enabled else None,
    }


def main(argv: list[str] | None = None) -> None:
    args = _parse_args(argv)
    from undercurrent.common.settings import get_settings

    root = Path(args.bronze_root) if args.bronze_root else Path(get_settings().bronze_dir)
    if not root.exists():
        print(f"bronze missing: {root}", file=sys.stderr)
        raise SystemExit(3)
    dates = (
        [args.date]
        if args.date
        else [d.strip() for d in str(args.dates).split(",") if d.strip()]
    )
    if not dates:
        print("no dates", file=sys.stderr)
        raise SystemExit(2)

    if len(dates) == 1 or int(args.jobs) <= 1:
        worst = 0
        for d in dates:
            code, state, issues, timer = run_ingest(
                session_date=d,
                bronze_root=root,
                provider=args.provider,
                dry_run=args.dry_run,
                run_id=args.run_id,
                profile=bool(args.profile),
                write_cache=bool(args.write_cache),
            )
            counts = _issue_counts(issues)
            print(
                f"ingest done date={d} code={code} frames={state.frames_seen} "
                f"malformed={state.malformed_decode} regress={state.stale_regress} "
                f"suppressed={state.suppressed_identical} issues={len(issues)} "
                f"oi_non_null={state.oi_non_null} peak_rss_mb={state.peak_rss_mb!r}"
            )
            print(f"issue_counts={counts}")
            if args.profile:
                print(timer.summary_line(prefix="profile_ingest"))
            worst = max(worst, code)
        raise SystemExit(worst)

    payloads = [
        {
            "date": d,
            "bronze_root": str(root),
            "provider": args.provider,
            "dry_run": args.dry_run,
            "run_id": args.run_id,
            "profile": bool(args.profile),
            "write_cache": bool(args.write_cache),
        }
        for d in dates
    ]
    worst = 0
    with ProcessPoolExecutor(max_workers=int(args.jobs)) as pool:
        futs = [pool.submit(_ingest_one, p) for p in payloads]
        for fut in as_completed(futs):
            r = fut.result()
            print(
                f"ingest done date={r['date']} code={r['code']} frames={r['frames']} "
                f"malformed={r['malformed']} regress={r['regress']} "
                f"suppressed={r['suppressed']} issues={r['issues']} "
                f"oi_non_null={r['oi_non_null']} peak_rss_mb={r['peak_rss_mb']!r}"
            )
            print(f"issue_counts={r['issue_counts']}")
            if r.get("profile"):
                print(r["profile"])
            code_i = r["code"]
            worst = max(worst, int(code_i) if isinstance(code_i, int) else 0)
    raise SystemExit(worst)


if __name__ == "__main__":
    main()
