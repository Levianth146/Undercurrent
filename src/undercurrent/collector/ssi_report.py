"""SSI backfill quality report — gaps, overlap classes, JUMP_EXCEEDS_BAND."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import yaml

from undercurrent.common.clock import now_hcm


@dataclass
class FieldChange:
    field: str
    old: Any
    new: Any


@dataclass
class OverlapClass:
    symbol: str
    session_date: date
    status: str  # IDENTICAL | CORRECTION
    changes: list[FieldChange] = field(default_factory=list)


@dataclass
class JumpAnomaly:
    symbol: str
    session_date: date
    ret: float
    band: float
    exchange: str
    code: str = "JUMP_EXCEEDS_BAND"


def load_market_rules(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    return data if isinstance(data, dict) else {}


def price_band(rules: dict[str, Any], exchange: str = "HOSE") -> float:
    bands = rules.get("price_band") or {}
    key = exchange.upper()
    val = bands.get(key) or bands.get("HOSE") or 0.07
    return float(val)


def exchange_at(
    symbol: str,
    session_date: date,
    *,
    rules: dict[str, Any],
    symbol_exchange: dict[str, str] | None = None,
) -> str:
    """Board for jump band at ``session_date``.

    Prefer ``exchange_history`` for that date; else securities-info board; else HOSE.
    """
    hist = (rules.get("exchange_history") or {}).get(symbol) or []
    for entry in hist:
        if not isinstance(entry, dict):
            continue
        until_raw = entry.get("until")
        ex = entry.get("exchange")
        if until_raw is None or ex is None:
            continue
        until = date.fromisoformat(str(until_raw)[:10])
        if session_date <= until:
            return str(ex).upper()
    if symbol_exchange and symbol in symbol_exchange:
        return str(symbol_exchange[symbol]).upper()
    return "HOSE"


def parse_trading_date(raw: str) -> date | None:
    s = raw.strip().replace("-", "/")
    parts = s.split("/")
    if len(parts) != 3:
        try:
            return date.fromisoformat(raw.strip()[:10])
        except ValueError:
            return None
    try:
        a, b, c = (int(parts[0]), int(parts[1]), int(parts[2]))
    except ValueError:
        return None
    # YYYY/MM/DD vs DD/MM/YYYY
    if a > 31:
        y, m, d = a, b, c
    else:
        d, m, y = a, b, c
    try:
        return date(y, m, d)
    except ValueError:
        return None


def _num(v: Any) -> float | None:
    if v is None:
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def rows_from_payload(payload: dict[str, Any]) -> list[dict[str, Any]]:
    data = payload.get("data") or payload
    if isinstance(data, list):
        return [r for r in data if isinstance(r, dict)]
    if isinstance(data, dict):
        for k in ("content", "items", "data"):
            inner = data.get(k)
            if isinstance(inner, list):
                return [r for r in inner if isinstance(r, dict)]
    return []


def session_map_from_bronze_rows(
    bronze_rows: list[dict[str, Any]],
) -> dict[tuple[str, date], dict[str, Any]]:
    """Map (symbol, session_date) → latest row fields by recv_ts."""
    best: dict[tuple[str, date], tuple[str, dict[str, Any]]] = {}
    for rec in bronze_rows:
        req = rec.get("request") or {}
        symbol = str(req.get("symbol") or rec.get("key") or "")
        payload = rec.get("payload_json") or {}
        if not isinstance(payload, dict):
            continue
        for row in rows_from_payload(payload):
            td = row.get("trading_date") or row.get("TradingDate")
            if not td:
                continue
            d = parse_trading_date(str(td))
            if not d:
                continue
            sym = str(row.get("symbol") or row.get("Symbol") or symbol)
            recv = str(rec.get("recv_ts") or "")
            key = (sym, d)
            prev = best.get(key)
            if prev is None or recv >= prev[0]:
                best[key] = (recv, row)
    return {k: v[1] for k, v in best.items()}


def exchanges_from_bronze_rows(bronze_rows: list[dict[str, Any]]) -> dict[str, str]:
    """Latest board/exchange from securities-info shaped bronze rows."""
    out: dict[str, str] = {}
    for rec in bronze_rows:
        payload = rec.get("payload_json") or {}
        if not isinstance(payload, dict):
            continue
        for row in rows_from_payload(payload):
            sym = row.get("symbol") or row.get("Symbol")
            board = row.get("board") or row.get("exchange") or row.get("Board")
            if not sym or board is None:
                continue
            # Enum value or string
            if hasattr(board, "value"):
                board = board.value
            b = str(board).upper()
            if b in {"HOSE", "HNX", "UPCOM"}:
                out[str(sym)] = b
    return out


def classify_overlap(
    prior_rows: dict[tuple[str, date], dict[str, Any]],
    new_rows: dict[tuple[str, date], dict[str, Any]],
) -> list[OverlapClass]:
    out: list[OverlapClass] = []
    for key, new in new_rows.items():
        old = prior_rows.get(key)
        if old is None:
            continue
        changes: list[FieldChange] = []
        fields = set(old) | set(new)
        for f in sorted(fields):
            if old.get(f) != new.get(f):
                changes.append(FieldChange(field=f, old=old.get(f), new=new.get(f)))
        status = "CORRECTION" if changes else "IDENTICAL"
        out.append(
            OverlapClass(symbol=key[0], session_date=key[1], status=status, changes=changes)
        )
    return out


def close_series(
    rows: dict[tuple[str, date], dict[str, Any]], symbol: str
) -> list[tuple[date, float]]:
    series: list[tuple[date, float]] = []
    for (sym, d), row in sorted(rows.items(), key=lambda x: x[0][1]):
        if sym != symbol:
            continue
        px = _num(row.get("close_price") or row.get("ClosePrice") or row.get("close_adj"))
        if px is not None and px > 0:
            series.append((d, px))
    return series


def find_jumps(
    rows: dict[tuple[str, date], dict[str, Any]],
    *,
    rules: dict[str, Any],
    exchange: str = "HOSE",
    equity_symbols: set[str] | None = None,
    symbol_exchange: dict[str, str] | None = None,
) -> list[JumpAnomaly]:
    """Band jumps for equities only (indexes excluded). Band is per exchange at date."""
    _ = exchange  # default when history/info missing
    symbols = sorted({s for s, _ in rows})
    if equity_symbols is not None:
        symbols = [s for s in symbols if s in equity_symbols]
    anomalies: list[JumpAnomaly] = []
    for sym in symbols:
        series = close_series(rows, sym)
        for i in range(1, len(series)):
            d0, p0 = series[i - 1]
            d1, p1 = series[i]
            if p0 <= 0:
                continue
            ex = exchange_at(
                sym, d1, rules=rules, symbol_exchange=symbol_exchange
            )
            band = price_band(rules, ex) + 0.005
            ret = (p1 - p0) / p0
            if abs(ret) > band:
                anomalies.append(
                    JumpAnomaly(
                        symbol=sym,
                        session_date=d1,
                        ret=ret,
                        band=band,
                        exchange=ex,
                    )
                )
    return anomalies


def weekday_calendar(start: date, end: date, holidays: set[date]) -> list[date]:
    out: list[date] = []
    cur = start
    while cur <= end:
        if cur.weekday() < 5 and cur not in holidays:
            out.append(cur)
        cur += timedelta(days=1)
    return out


def split_missing_pre_listing(
    calendar: list[date], have: set[date]
) -> tuple[list[date], list[date]]:
    """Return (missing, pre_listing). Gaps before first session → PRE_LISTING."""
    if not have:
        return [d for d in calendar if d not in have], []
    first = min(have)
    missing: list[date] = []
    pre: list[date] = []
    for d in calendar:
        if d in have:
            continue
        if d < first:
            pre.append(d)
        else:
            missing.append(d)
    return missing, pre


def render_report(
    *,
    run_date: date,
    universe_origins: dict[str, set[str]],
    neo_message: str | None,
    diffs: dict[str, list[str]],
    sessions_per_symbol: dict[str, int],
    missing: dict[str, list[date]],
    overlaps: list[OverlapClass],
    jumps: list[JumpAnomaly],
    suspicious: list[str],
    failures: list[str],
    empty_windows: list[str] | None = None,
    run_symbols: list[str] | None = None,
    pre_listing: dict[str, list[date]] | None = None,
) -> str:
    lines = [
        f"# SSI backfill report — {run_date.isoformat()}",
        "",
        f"Generated: {now_hcm().isoformat()}",
        "",
        "## Scope",
    ]
    scope = run_symbols or []
    if scope:
        lines.append(f"- This run: {', '.join(scope)}")
    else:
        lines.append("- This run: (none)")
    lines.extend(["", "## Universe"])
    if neo_message:
        lines.append(f"- {neo_message}")
    lines.append("- Origins:")
    for sym in sorted(universe_origins):
        tags = ",".join(sorted(universe_origins[sym]))
        lines.append(f"  - {sym}: {tags}")
    lines.append("- Diffs:")
    for k, vals in sorted(diffs.items()):
        lines.append(f"  - {k}: {', '.join(vals) if vals else '(none)'}")
    lines.extend(["", "## Sessions per symbol"])
    for sym, n in sorted(sessions_per_symbol.items()):
        lines.append(f"- {sym}: {n}")
    lines.extend(["", "## Missing vs calendar"])
    for sym, dates in sorted(missing.items()):
        if dates:
            lines.append(
                f"- {sym}: {', '.join(d.isoformat() for d in dates[:20])}"
                + ("…" if len(dates) > 20 else "")
            )
        else:
            lines.append(f"- {sym}: (none)")
    lines.extend(["", "## PRE_LISTING"])
    pre = pre_listing or {}
    if not any(pre.values()):
        lines.append("- (none)")
    else:
        for sym, dates in sorted(pre.items()):
            if not dates:
                continue
            lines.append(
                f"- {sym}: {', '.join(d.isoformat() for d in dates[:20])}"
                + ("…" if len(dates) > 20 else "")
            )
    lines.extend(["", "## Overlap classification"])
    if not overlaps:
        lines.append("- (none)")
    for o in overlaps:
        if o.status == "IDENTICAL":
            lines.append(f"- {o.symbol} {o.session_date}: IDENTICAL")
        else:
            ch = "; ".join(f"{c.field}: {c.old!r}→{c.new!r}" for c in o.changes)
            lines.append(f"- {o.symbol} {o.session_date}: CORRECTION ({ch})")
    lines.extend(["", "## JUMP_EXCEEDS_BAND"])
    if not jumps:
        lines.append("- (none)")
    for j in jumps:
        lines.append(
            f"- {j.symbol} {j.session_date}: return={j.ret:.4f} band={j.band:.4f} "
            f"exchange={j.exchange}"
        )
    lines.extend(["", "## EMPTY_WINDOW"])
    empty = empty_windows or []
    if not empty:
        lines.append("- (none)")
    else:
        lines.extend(f"- {e}" for e in empty)
    lines.extend(["", "## Other suspicious"])
    if not suspicious:
        lines.append("- (none)")
    else:
        lines.extend(f"- {s}" for s in suspicious)
    lines.extend(["", "## Failures"])
    if not failures:
        lines.append("- (none)")
    else:
        lines.extend(f"- {f}" for f in failures)
    lines.append("")
    return "\n".join(lines)


def write_report(path: Path, body: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    return path
