"""CLI: bronze → decode → map → DQ → silver upsert (thin wrapper of shared pipeline)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from undercurrent.dq.state import IngestState
from undercurrent.dq.types import Issue
from undercurrent.store.pipeline import BATCH_SIZE, run_pipeline

__all__ = ["BATCH_SIZE", "main", "run_ingest"]


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="undercurrent-ingest")
    p.add_argument("--date", required=True, help="YYYY-MM-DD session date")
    p.add_argument("--bronze-root", default=None)
    p.add_argument("--provider", default="all", choices=["neo", "ssi", "all", "NEO", "SSI"])
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--run-id", default=None)
    return p.parse_args(argv)


def run_ingest(
    *,
    session_date: str,
    bronze_root: Path,
    provider: str = "all",
    dry_run: bool = False,
    run_id: str | None = None,
) -> tuple[int, IngestState, list[Issue]]:
    """F002 ingest = shared pipeline with bars disabled."""
    return run_pipeline(
        session_date=session_date,
        bronze_root=bronze_root,
        provider=provider,
        dry_run=dry_run,
        run_id=run_id,
        bars_enabled=False,
    )


def _issue_counts(issues: list[Issue]) -> dict[str, int]:
    out: dict[str, int] = {}
    for i in issues:
        out[i.issue_type] = out.get(i.issue_type, 0) + 1
    return out


def main(argv: list[str] | None = None) -> None:
    args = _parse_args(argv)
    from undercurrent.common.settings import get_settings

    root = Path(args.bronze_root) if args.bronze_root else Path(get_settings().bronze_dir)
    if not root.exists():
        print(f"bronze missing: {root}", file=sys.stderr)
        raise SystemExit(3)
    code, state, issues = run_ingest(
        session_date=args.date,
        bronze_root=root,
        provider=args.provider,
        dry_run=args.dry_run,
        run_id=args.run_id,
    )
    counts = _issue_counts(issues)
    print(
        f"ingest done code={code} frames={state.frames_seen} "
        f"malformed={state.malformed_decode} regress={state.stale_regress} "
        f"suppressed={state.suppressed_identical} issues={len(issues)} "
        f"oi_non_null={state.oi_non_null} peak_rss_mb={state.peak_rss_mb!r}"
    )
    print(f"issue_counts={counts}")
    raise SystemExit(code)


if __name__ == "__main__":
    main()
