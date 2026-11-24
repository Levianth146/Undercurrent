"""CLI for `make health`."""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

from undercurrent.collector.health import (
    annotate_stream_stale,
    evaluate_exit_code,
    read_health,
)
from undercurrent.collector.stream_stale import load_stream_stale_sec
from undercurrent.common.settings import get_settings
from undercurrent.market_rules.rules import session_phase_at


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Undercurrent collector health")
    parser.add_argument("--cont", action="store_true", help="Evaluate CONT rules")
    parser.add_argument("--path", default=None)
    args = parser.parse_args(argv)
    settings = get_settings()
    path = args.path or settings.collector_health_path
    snap = read_health(path)
    now = datetime.now(tz=ZoneInfo(settings.tz))
    phase = None
    try:
        phase = session_phase_at("HOSE", now)
    except Exception:  # noqa: BLE001
        phase = None
    stale_sec = load_stream_stale_sec()
    if snap:
        snap = annotate_stream_stale(
            snap, now=now, phase=phase, stream_stale_sec=stale_sec
        )
    code = evaluate_exit_code(
        snap,
        cont=args.cont,
        stall_threshold_sec=settings.stall_threshold_sec,
        now=now,
        phase=phase,
        stream_stale_sec=stale_sec,
    )
    if snap:
        print(json_dumps_safe(snap))
    else:
        print("no health snapshot", file=sys.stderr)
    return code


def json_dumps_safe(obj: object) -> str:
    import json

    return json.dumps(obj, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    raise SystemExit(main())
