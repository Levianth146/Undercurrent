"""CORPORATE_ACTION_REBASE state: pending manifest, bronze markers, all-or-nothing checks.

A full-history refetch is applied only when complete. Before any changed raw row
reaches bronze, the backfill writes an ``ssi_rebase`` intent marker ``begin`` (on
disk before the rows). It writes ``commit`` only if every window succeeded, every
stored date came back and the new series has no basis break. Ingest applies nothing
of an attempt without ``commit``, nor rows another connection fetched while the
symbol's marker was open. The verdict lives in bronze (the pending manifest is a
convenience copy), so replay stays deterministic.
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping, Sequence
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

from undercurrent.collector.bronze_models import BronzeFrameRecord
from undercurrent.collector.bronze_writer import BronzeWriter, read_bronze_file
from undercurrent.collector.ssi_report import exchange_at
from undercurrent.common.clock import now_hcm
from undercurrent.dq.corporate_action import (
    CloseChange,
    PricePoint,
    RebaseThresholds,
    basis_breaks,
    detect_rebases,
    reference_gap,
)
from undercurrent.market_rules.rules import is_trading_day, tick_size
from undercurrent.providers.ssi.mapper import map_equity_daily

MARKER_TOPIC = "ssi_rebase"
DETAIL_KEYS = ("reason", "factor", "first_date", "last_date", "n_rows")
RawSeries = Mapping[date, Mapping[str, Any]]
_CENT = Decimal("0.01")  # ref.daily_bar NUMERIC(…,2)


def pending_path(bronze_dir: Path) -> Path:
    return bronze_dir / "_manifests" / "ssi_rebase_pending.json"


def load_pending(bronze_dir: Path) -> dict[str, dict[str, Any]]:
    """symbol → details of a rebase whose full history is not yet applied."""
    path = pending_path(bronze_dir)
    if not path.is_file():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    return {str(k): dict(v) for k, v in (raw.get("symbols") or {}).items()}


def save_pending(bronze_dir: Path, pending: Mapping[str, Mapping[str, Any]]) -> None:
    path = pending_path(bronze_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps({"symbols": pending}, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(tmp, path)


def fsync_path(path: Path) -> None:
    """Force ``path`` and its directory entry to disk."""
    for target in (path, path.parent):
        fd = os.open(target, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def append_marker(
    writer: BronzeWriter,
    *,
    conn_id: str,
    session_date: date,
    symbol: str,
    phase: str,
    details: Mapping[str, Any],
) -> None:
    path = writer.write(
        BronzeFrameRecord(
            provider="SSI",
            topic=MARKER_TOPIC,
            recv_ts=now_hcm(),
            session_date=session_date,
            conn_id=conn_id,
            seq=writer.next_seq(conn_id),
            encoding="json",
            payload_json={**details, "symbol": symbol, "phase": phase},
            key=symbol,
            v=1,
        )
    )
    fsync_path(path)


def read_markers(bronze_dir: Path, session_date: str | None = None) -> list[dict[str, Any]]:
    """Marker payloads (+ ``conn_id``, ``recv_ts``) in write order; one day, or all days."""
    day = session_date or "*"
    found: list[tuple[str, int, dict[str, Any]]] = []
    for path in bronze_dir.glob(f"{day}/SSI/{MARKER_TOPIC}-*.jsonl.zst"):
        for rec in read_bronze_file(path):
            payload = rec.get("payload_json")
            if isinstance(payload, dict):
                recv = str(rec.get("recv_ts") or "")
                row = {**payload, "conn_id": str(rec.get("conn_id") or ""), "recv_ts": recv}
                found.append((recv, int(str(rec.get("seq") or 0)), row))
    return [row for _, _, row in sorted(found, key=lambda t: (t[0], t[1]))]


def _instant(recv_ts: str) -> datetime:
    return datetime.fromisoformat(recv_ts.replace("Z", "+00:00"))


class RebaseGate:
    """Which bronze daily rows ingest applies, judged from the markers of all days.

    ``markers`` is ``read_markers`` output (write order). A marker is open from its
    ``begin`` until a later ``commit`` of the same symbol. Only markers written at or
    before a row's fetch time can refuse it, so later days never change earlier ones.
    """

    def __init__(self, markers: Sequence[Mapping[str, Any]]) -> None:
        self._markers = list(markers)
        self._begun = {(m["conn_id"], m["symbol"]) for m in markers if m["phase"] == "begin"}
        self._committed = {
            (m["conn_id"], m["symbol"]) for m in markers if m["phase"] == "commit"
        }

    def open_marker(self, symbol: str, at: datetime | None = None) -> Mapping[str, Any] | None:
        """The ``begin`` still open for ``symbol`` at ``at`` (default: now)."""
        current: Mapping[str, Any] | None = None
        for m in self._markers:
            if m["symbol"] != symbol:
                continue
            if at is not None and _instant(m["recv_ts"]) > at:
                break
            current = m if m["phase"] == "begin" else None
        return current

    def open_symbols(self) -> dict[str, Mapping[str, Any]]:
        found = {str(m["symbol"]): self.open_marker(str(m["symbol"])) for m in self._markers}
        return {symbol: m for symbol, m in found.items() if m is not None}

    def refuses(self, conn_id: str, symbol: str, recv_ts: datetime) -> bool:
        """True when ingest must not apply this connection's rows for ``symbol``."""
        key = (conn_id, symbol)
        if key in self._committed:
            return False
        if key in self._begun:
            return True
        return self.open_marker(symbol, recv_ts) is not None


def pending_symbols(bronze_dir: Path) -> dict[str, dict[str, Any]]:
    """symbol → details: open bronze markers plus the pending manifest."""
    open_now = RebaseGate(read_markers(bronze_dir)).open_symbols()
    out = {s: {k: m.get(k) for k in DETAIL_KEYS} for s, m in open_now.items()}
    for symbol, info in load_pending(bronze_dir).items():
        out[symbol] = {**out.get(symbol, {}), **info}
    return out


def accepted_records(records: Sequence[dict[str, Any]], gate: RebaseGate) -> list[dict[str, Any]]:
    """Raw bronze records ingest would apply."""
    return [
        r
        for r in records
        if not gate.refuses(
            str(r.get("conn_id") or ""), str(r.get("key") or ""), _instant(str(r["recv_ts"]))
        )
    ]


def _bar_values(row: Mapping[str, Any]) -> tuple[Decimal | None, int | None, Decimal | None]:
    bar = map_equity_daily(dict(row))
    cent = [
        None if v is None else v.quantize(_CENT, ROUND_HALF_UP)
        for v in (bar.close_px, bar.value_vnd)
    ]
    return cent[0], bar.volume, cent[1]


def detect(
    symbol: str,
    *,
    prior: RawSeries,
    fetched: RawSeries,
    rules: dict[str, Any],
    thresholds: RebaseThresholds,
) -> dict[str, Any] | None:
    """Why ``symbol`` needs its full history again, or None.

    ``prior`` / ``fetched`` map session_date → raw SSI row. Two checks: stored rows
    rewritten by one factor; else a new row whose reference price disagrees with
    the stored previous close (ex-date, HOSE/HNX only).
    """
    changes: list[CloseChange] = []
    for d in sorted(set(prior) & set(fetched)):
        old_close, old_vol, old_val = _bar_values(prior[d])
        new_close, new_vol, new_val = _bar_values(fetched[d])
        if old_close is None or new_close is None or old_close == new_close:
            continue
        changes.append(
            CloseChange(symbol, d, old_close, new_close, old_vol, new_vol, old_val, new_val)
        )
    rebases = detect_rebases(changes, thresholds)
    if rebases:
        dates = sorted({d for r in rebases for d in r.dates})
        return _details("rewritten_history", rebases[-1].factor, dates)

    merged = sorted(set(prior) | set(fetched))
    for prev, d in zip(merged, merged[1:], strict=False):
        if d in prior or prev not in prior or not _consecutive_sessions(prev, d, rules):
            continue
        if "UPCOM" in {exchange_at(symbol, x, rules=rules) for x in (prev, d)}:
            continue
        prev_close = _bar_values(prior[prev])[0]
        close = _bar_values(fetched[d])[0]
        change = fetched[d].get("price_change")
        if prev_close is None or close is None or change is None:
            continue
        factor = reference_gap(
            prev_close=prev_close,
            close=close,
            price_change=Decimal(str(change)),
            tick=tick_size(exchange_at(symbol, d, rules=rules), prev_close, config=rules),
            thresholds=thresholds,
        )
        if factor is not None:
            return _details("reference_gap", factor, [d])
    return None


def _consecutive_sessions(prev: date, d: date, rules: dict[str, Any]) -> bool:
    """No trading day lies between ``prev`` and ``d`` (SSI may publish a day late)."""
    return not any(
        is_trading_day(prev + timedelta(days=i), config=rules) for i in range(1, (d - prev).days)
    )


def _details(reason: str, factor: float | None, dates: Sequence[date]) -> dict[str, Any]:
    return {
        "reason": reason,
        "factor": None if factor is None else round(factor, 6),
        "first_date": dates[0].isoformat() if dates else None,
        "last_date": dates[-1].isoformat() if dates else None,
        "n_rows": len(dates),
    }


def forced_details() -> dict[str, Any]:
    return _details("forced", None, [])


def check_failed_details() -> dict[str, Any]:
    """The rebase check itself raised: assume the fetched rows changed history."""
    return _details("check_failed", None, [])


def full_history_failure(
    symbol: str,
    *,
    prior: RawSeries,
    fetched: RawSeries,
    rules: dict[str, Any],
    thresholds: RebaseThresholds,
) -> str | None:
    """Why a complete-looking full refetch must not be applied, or None."""
    missing = sorted(set(prior) - set(fetched))
    if missing:
        return f"{len(missing)} stored dates not returned (first {missing[0]})"
    series: list[PricePoint] = []
    for d in sorted(fetched):
        close = _bar_values(fetched[d])[0]
        if close is None:
            return f"no close for {d}"
        pct = fetched[d].get("price_change_percent")
        series.append(
            PricePoint(
                session_date=d,
                close=close,
                change_pct=None if pct is None else float(pct),
                exchange=exchange_at(symbol, d, rules=rules),
            )
        )
    breaks = basis_breaks(
        series,
        tick_for=lambda ex, px: tick_size(ex, px, config=rules),
        thresholds=thresholds,
    )
    if breaks:
        prev, day, factor = breaks[0]
        return f"{len(breaks)} basis break(s), first {prev}→{day} factor {factor:.4f}"
    return None
