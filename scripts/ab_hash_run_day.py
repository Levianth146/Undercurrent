#!/usr/bin/env python3
"""Run one dry-run day with git_sha patched; append hashes to _ab_hash_results.json."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--date", required=True)
    p.add_argument("--git-sha", default="ced1fdd4ba1d")
    p.add_argument("--source", choices=["bronze", "cache"], default="bronze")
    p.add_argument(
        "--results",
        default="reports/perf/_ab_hash_v2_results.json",
        help="JSON results path",
    )
    args = p.parse_args()

    cache = Path("cache/accepted") / args.date
    renamed = None
    if args.source == "bronze" and cache.is_dir():
        renamed = cache.with_name(cache.name + ".__ab_hide")
        if renamed.exists():
            # leftover from crash
            pass
        else:
            cache.rename(renamed)

    py = r"""
import sys
from undercurrent.engine import run_id as rid
fixed = sys.argv[1]
rid.git_sha = lambda **kw: fixed[:12]
from undercurrent.engine import main as em
raise SystemExit(em.main([
    "--mode","REPLAY","--date",sys.argv[2],"--bronze-root","bronze",
    "--dry-run","--modules","bars,A,B",
]))
"""
    try:
        proc = subprocess.run(
            [sys.executable, "-c", py, args.git_sha, args.date],
            cwd=str(Path.cwd()),
            capture_output=True,
            text=True,
            check=False,
        )
    finally:
        if renamed is not None and renamed.is_dir() and not cache.exists():
            renamed.rename(cache)

    out = (proc.stdout or "") + (proc.stderr or "")
    Path(f"reports/perf/_ab_run_{args.date}_{args.source}.log").write_text(out, encoding="utf-8")
    if proc.returncode != 0:
        print(out[-4000:], file=sys.stderr)
        return proc.returncode

    def grab(name: str) -> str:
        m = re.search(rf"{name}=([0-9a-f]{{64}}|sha256:[0-9a-f]{{64}})", out)
        if not m:
            raise SystemExit(f"missing {name} in engine output")
        return m.group(1)

    row: dict[str, Any] = {
        "date": args.date,
        "source": args.source,
        "git": args.git_sha[:12],
        "bars_hash": grab("bars_hash") if "bars_hash=" in out else "",
        "metrics_alerts_hash": grab("metrics_alerts_hash"),
        "book_events_alerts_hash": grab("book_events_alerts_hash"),
    }
    # Prefer the dry-run summary line hashes (unprefixed hex for A/B)
    m = re.search(
        r"dry-run bars_hash=(\S+) metrics_alerts_hash=([0-9a-f]{64}) "
        r"book_events_alerts_hash=([0-9a-f]{64})",
        out,
    )
    if m:
        row["bars_hash"] = m.group(1)
        row["metrics_alerts_hash"] = m.group(2)
        row["book_events_alerts_hash"] = m.group(3)

    path = Path(args.results)
    data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []
    data = [
        r
        for r in data
        if not (
            r["date"] == args.date
            and r["source"] == args.source
            and r.get("git") == row["git"]
        )
    ]
    data.append(row)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(json.dumps(row, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
