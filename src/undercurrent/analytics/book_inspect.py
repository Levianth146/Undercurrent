"""book_inspect — raw accepted snapshots around a book_event (evidence CLI).

contracts/cli.md / exit-codes.md.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="undercurrent-book-inspect")
    parser.add_argument("--date", required=True, help="Session date YYYY-MM-DD")
    parser.add_argument("--event-id", required=True, type=int)
    parser.add_argument("--pad-sec", type=float, default=5.0)
    parser.add_argument(
        "--bronze-root",
        default="./bronze",
        help="Bronze root for snapshot fallback when DB has no run",
    )
    parser.add_argument(
        "--report-dir",
        default="reports/book",
        help="Directory with YYYY-MM-DD.json dry-run / session reports",
    )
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


def _load_event_from_report(
    session_date: str, event_id: int, *, report_dir: Path
) -> dict[str, Any] | None:
    path = report_dir / f"{session_date}.json"
    if not path.is_file():
        return None
    payload = json.loads(path.read_text(encoding="utf-8"))
    for key in ("pulls", "events"):
        for ev in payload.get(key) or []:
            if int(ev.get("event_id", -1)) == event_id:
                return dict(ev)
    # sweeps etc. may only be in events
    return None


def _snaps_from_bronze(
    *,
    session_date: str,
    symbol: str,
    t0: datetime,
    t1: datetime,
    pad_sec: float,
    bronze_root: Path,
) -> list[dict[str, Any]]:
    """Decode bronze quotes for ``symbol`` in [t0−pad, t1+pad]."""
    from undercurrent.providers.neo.decode import DecodeSuccess, decode_frame
    from undercurrent.providers.neo.mapper import map_stock_info_quote
    from undercurrent.providers.neo.topics import stock_info_bronze_topics
    from undercurrent.store.bronze_reader import iter_bronze_merged

    stock_topics = stock_info_bronze_topics()
    lo = t0 - timedelta(seconds=pad_sec)
    hi = t1 + timedelta(seconds=pad_sec)
    out: list[dict[str, Any]] = []
    if not bronze_root.is_dir():
        return out
    for rec in iter_bronze_merged(bronze_root, session_date, provider="NEO"):
        if rec.topic not in stock_topics:
            continue
        rts = rec.recv_ts
        if rts is None:
            continue
        if rts.tzinfo is None:
            rts = rts.replace(tzinfo=HCM)
        if rts < lo - timedelta(seconds=2) or rts > hi + timedelta(seconds=2):
            continue
        result = decode_frame(bytes(rec.payload))
        # Decoder emits the canonical Avro name ("stockInfo") regardless of bronze topic
        if not isinstance(result, DecodeSuccess) or result.topic != "stockInfo":
            continue
        if str(result.fields.get("symbol") or "") != symbol:
            continue
        if rts < lo or rts > hi:
            continue
        quote, _ = map_stock_info_quote(
            result.fields,
            recv_ts=rts,
            raw=bytes(rec.payload),
            bronze_ref=f"{Path(rec.path).name}:{rec.seq}",
            phase="CONT_AM",
        )
        out.append(
            {
                "ts": quote.exchange_ts,
                "cum_vol": quote.cum_vol,
                "last_px": quote.last_px,
                "bronze_ref": quote.bronze_ref,
                "bid_px_1": quote.bid_px_1,
                "bid_qty_1": quote.bid_qty_1,
                "bid_px_2": quote.bid_px_2,
                "bid_qty_2": quote.bid_qty_2,
                "bid_px_3": quote.bid_px_3,
                "bid_qty_3": quote.bid_qty_3,
                "ask_px_1": quote.ask_px_1,
                "ask_qty_1": quote.ask_qty_1,
                "ask_px_2": quote.ask_px_2,
                "ask_qty_2": quote.ask_qty_2,
                "ask_px_3": quote.ask_px_3,
                "ask_qty_3": quote.ask_qty_3,
            }
        )
    return out


def _load_from_db(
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
    return dict(ev), [dict(s) for s in snaps]


def _load_event_and_snaps(
    session_date: str,
    event_id: int,
    *,
    bronze_root: Path,
    report_dir: Path,
    pad_sec: float,
) -> tuple[dict[str, Any] | None, list[dict[str, Any]], str]:
    """Prefer DB; fall back to reports/book JSON + bronze when DB has no run / missing cols."""
    db_err: str | None = None
    try:
        event, snaps = _load_from_db(session_date, event_id)
        if event is not None:
            return event, snaps, "db"
    except Exception as exc:  # noqa: BLE001
        db_err = str(exc)

    event = _load_event_from_report(session_date, event_id, report_dir=report_dir)
    if event is None:
        if db_err:
            raise RuntimeError(f"db error: {db_err}; report event not found")
        return None, [], "none"

    det = event.get("details") or {}
    if isinstance(det, str):
        det = json.loads(det)
    t0 = det.get("t0")
    t1 = det.get("t1") or event.get("ts")
    if isinstance(t0, str):
        t0 = datetime.fromisoformat(t0.replace("Z", "+00:00"))
    if isinstance(t1, str):
        t1 = datetime.fromisoformat(str(t1).replace("Z", "+00:00"))
    if not isinstance(t0, datetime):
        t0 = t1 if isinstance(t1, datetime) else datetime.now(tz=HCM)
    if not isinstance(t1, datetime):
        t1 = t0
    snaps = _snaps_from_bronze(
        session_date=session_date,
        symbol=str(event.get("symbol")),
        t0=t0,
        t1=t1,
        pad_sec=pad_sec,
        bronze_root=bronze_root,
    )
    return event, snaps, "report+bronze"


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
        event, snaps, src = _load_event_and_snaps(
            args.date,
            args.event_id,
            bronze_root=Path(args.bronze_root),
            report_dir=Path(args.report_dir),
            pad_sec=args.pad_sec,
        )
    except Exception as exc:  # noqa: BLE001
        print(f"load error: {exc}", file=sys.stderr)
        return 5

    if event is None:
        print("event not found for date", file=sys.stderr)
        return 3

    try:
        md = inspect_event(event=event, snapshots=snaps, pad_sec=args.pad_sec)
    except Exception as exc:  # noqa: BLE001
        print(f"inspect error: {exc}", file=sys.stderr)
        return 10
    print(f"<!-- source={src} -->")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
