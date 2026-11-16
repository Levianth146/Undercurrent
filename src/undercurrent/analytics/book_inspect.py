"""book_inspect — raw accepted snapshots around a book_event (evidence CLI).

contracts/cli.md / exit-codes.md.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="undercurrent-book-inspect")
    parser.add_argument("--date", required=True, help="Session date YYYY-MM-DD")
    parser.add_argument("--event-id", required=True, type=int)
    parser.add_argument("--pad-sec", type=float, default=5.0)
    return parser.parse_args(argv)


def _fmt_level(px: Any, qty: Any) -> str:
    if px is None and qty is None:
        return "—"
    return f"{px}×{qty}"


def render_snapshot_table(rows: list[dict[str, Any]]) -> str:
    """Markdown table of snapshots in the inspect window."""
    lines = [
        "| time_hcm | bid1 | bid2 | bid3 | ask1 | ask2 | ask3 | cum_vol | last | bronze |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        ts = r.get("ts") or r.get("exchange_ts") or r.get("recv_ts")
        if isinstance(ts, datetime):
            ts_s = ts.astimezone(HCM).isoformat()
        else:
            ts_s = str(ts)
        bronze = r.get("bronze_ref") or r.get("bronze_refs") or ""
        if isinstance(bronze, (list, dict)):
            bronze = json.dumps(bronze, ensure_ascii=False)
        lines.append(
            "| "
            + " | ".join(
                [
                    ts_s,
                    _fmt_level(r.get("bid_px_1"), r.get("bid_qty_1")),
                    _fmt_level(r.get("bid_px_2"), r.get("bid_qty_2")),
                    _fmt_level(r.get("bid_px_3"), r.get("bid_qty_3")),
                    _fmt_level(r.get("ask_px_1"), r.get("ask_qty_1")),
                    _fmt_level(r.get("ask_px_2"), r.get("ask_qty_2")),
                    _fmt_level(r.get("ask_px_3"), r.get("ask_qty_3")),
                    str(r.get("cum_vol", "—")),
                    str(r.get("last_px", "—")),
                    str(bronze),
                ]
            )
            + " |"
        )
    return "\n".join(lines)


def inspect_event(
    *,
    event: dict[str, Any],
    snapshots: list[dict[str, Any]],
    pad_sec: float = 5.0,
) -> str:
    """Filter snapshots to [t0−pad, t1+pad] and render markdown."""
    det = event.get("details") or {}
    if isinstance(det, str):
        try:
            det = json.loads(det)
        except json.JSONDecodeError:
            det = {}
    t0 = det.get("t0")
    t1 = det.get("t1") or event.get("ts")
    if isinstance(t0, str):
        t0 = datetime.fromisoformat(t0.replace("Z", "+00:00"))
    if isinstance(t1, str):
        t1 = datetime.fromisoformat(t1.replace("Z", "+00:00"))
    if not isinstance(t1, datetime):
        msg = "event missing t1/ts"
        raise ValueError(msg)
    if not isinstance(t0, datetime):
        t0 = t1
    lo = t0 - timedelta(seconds=pad_sec)
    hi = t1 + timedelta(seconds=pad_sec)
    window: list[dict[str, Any]] = []
    for s in snapshots:
        ts = s.get("ts") or s.get("exchange_ts") or s.get("recv_ts")
        if isinstance(ts, str):
            ts = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        if not isinstance(ts, datetime):
            continue
        if lo <= ts <= hi:
            window.append(s)
    window.sort(key=lambda r: str(r.get("ts") or r.get("exchange_ts") or ""))
    header = (
        f"# book_inspect event_id={event.get('event_id')} "
        f"symbol={event.get('symbol')} kind={event.get('kind')} "
        f"side={event.get('side')}\n\n"
        f"Window: {lo.isoformat()} … {hi.isoformat()} (pad={pad_sec}s)\n\n"
    )
    return header + render_snapshot_table(window)


def _load_event_and_snaps(
    session_date: str, event_id: int
) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    from sqlalchemy import text

    from undercurrent.store.db import make_engine

    eng = make_engine()
    with eng.connect() as conn:
        ev = (
            conn.execute(
                text(
                    "SELECT event_id, ts, symbol, kind, side, price, qty, details, session_date "
                    "FROM analytics.book_event WHERE event_id = :eid"
                ),
                {"eid": event_id},
            )
            .mappings()
            .first()
        )
        if ev is None:
            return None, []
        if str(ev["session_date"]) != session_date:
            return None, []
        symbol = ev["symbol"]
        det = ev["details"] or {}
        if isinstance(det, str):
            det = json.loads(det)
        t0 = det.get("t0")
        t1 = det.get("t1") or ev["ts"]
        # Broad fetch; Python filters pad window
        snaps = (
            conn.execute(
                text(
                    """
                    SELECT exchange_ts AS ts, symbol, cum_vol, last_px, bronze_ref,
                           bid_px_1, bid_qty_1, bid_px_2, bid_qty_2, bid_px_3, bid_qty_3,
                           ask_px_1, ask_qty_1, ask_px_2, ask_qty_2, ask_px_3, ask_qty_3
                    FROM mkt.quote_snapshot
                    WHERE session_date = :d AND symbol = :s
                    ORDER BY exchange_ts
                    """
                ),
                {"d": session_date, "s": symbol},
            )
            .mappings()
            .all()
        )
        _ = (t0, t1)
    return dict(ev), [dict(s) for s in snaps]


def main(argv: list[str] | None = None) -> int:
    """CLI entry — contracts/cli.md."""
    try:
        args = _parse_args(argv)
    except SystemExit as exc:
        code = exc.code
        return int(code) if isinstance(code, int) else 2

    try:
        from datetime import date as date_cls

        date_cls.fromisoformat(args.date)
    except ValueError:
        print("invalid --date", file=sys.stderr)
        return 2
    if args.event_id < 0:
        print("invalid --event-id", file=sys.stderr)
        return 2

    try:
        event, snaps = _load_event_and_snaps(args.date, args.event_id)
    except Exception as exc:  # noqa: BLE001
        print(f"db error: {exc}", file=sys.stderr)
        return 5

    if event is None:
        print("event not found for date", file=sys.stderr)
        return 3

    try:
        md = inspect_event(event=event, snapshots=snaps, pad_sec=args.pad_sec)
    except Exception as exc:  # noqa: BLE001
        print(f"inspect error: {exc}", file=sys.stderr)
        return 10
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
