"""Stale-stream watchdog — configs/dq.yaml ``stream_stale_sec`` (not engine hash)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from undercurrent.market_rules import is_trading_day


def load_stream_stale_sec(*, dq_cfg: dict[str, Any] | None = None) -> float:
    if dq_cfg is not None:
        return float(dq_cfg.get("stream_stale_sec", 30))
    from pathlib import Path

    import yaml

    path = Path("configs/dq.yaml")
    if not path.is_file():
        return 30.0
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return float(raw.get("stream_stale_sec", 30))


def is_stream_watch_phase(phase: str | None) -> bool:
    """ATO / CONT / ATC — not BREAK / PT / PLO / closed."""
    if not phase:
        return False
    p = str(phase).upper()
    if p in {"BREAK", "PT", "PLO", "CLOSED", "NONE"}:
        return False
    return p.startswith("ATO") or p.startswith("ATC") or p.startswith("CONT")


def stream_stale(
    *,
    now: datetime,
    last_recv_ts: datetime | None,
    phase: str | None,
    session_date: date | None = None,
    stream_stale_sec: float = 30.0,
    config: dict[str, Any] | None = None,
) -> bool:
    """True when trading-session active phase and recv silence > stream_stale_sec.

    Silent on holidays, weekends, and BREAK (closes BACKLOG #8).
    """
    d = session_date or now.date()
    if not is_trading_day(d, config=config):
        return False
    if not is_stream_watch_phase(phase):
        return False
    if last_recv_ts is None:
        return True
    return (now - last_recv_ts).total_seconds() > float(stream_stale_sec)
