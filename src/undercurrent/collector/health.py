"""Collector health snapshot — contracts/health.md."""

from __future__ import annotations

import json
from collections import deque
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

FuturesPath = Literal["stream", "rest_fallback", "unknown"]


class RollingMsgRate:
    """Rolling message rate from recv timestamps (default 60 s window → per-minute)."""

    def __init__(self, window_sec: float = 60.0) -> None:
        self.window_sec = window_sec
        self._recv_ts: deque[float] = deque()

    def note(self, now: datetime) -> None:
        t = now.timestamp()
        self._recv_ts.append(t)
        self._prune(t)

    def rate_per_min(self, now: datetime) -> float:
        t = now.timestamp()
        self._prune(t)
        # Count in window, scale to messages/minute (window_sec=60 → equals count).
        return len(self._recv_ts) * (60.0 / self.window_sec)

    def _prune(self, now_ts: float) -> None:
        cutoff = now_ts - self.window_sec
        while self._recv_ts and self._recv_ts[0] < cutoff:
            self._recv_ts.popleft()


@dataclass
class CollectorHealthSnapshot:
    ts: datetime
    auth_ok: bool
    streaming: bool
    last_recv_ts: datetime | None
    msg_per_min: float
    equity_coverage_pct: float
    futures_path: FuturesPath
    last_dq_codes: list[str]

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["ts"] = self.ts.isoformat()
        d["last_recv_ts"] = self.last_recv_ts.isoformat() if self.last_recv_ts else None
        return d


def write_health(path: str | Path, snap: CollectorHealthSnapshot) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(snap.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")


class HealthPublisher:
    """Throttle health file writes to ≤ 1/s."""

    def __init__(self, path: str | Path, *, min_interval_sec: float = 1.0) -> None:
        self.path = Path(path)
        self.min_interval_sec = min_interval_sec
        self._last_write: datetime | None = None

    def maybe_write(self, snap: CollectorHealthSnapshot, *, now: datetime) -> bool:
        if self._last_write is not None:
            if (now - self._last_write).total_seconds() < self.min_interval_sec:
                return False
        write_health(self.path, snap)
        self._last_write = now
        return True


def read_health(path: str | Path) -> dict[str, Any] | None:
    p = Path(path)
    if not p.exists():
        return None
    data: object = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return None
    return data


def evaluate_exit_code(
    snap: dict[str, Any] | None,
    *,
    cont: bool,
    stall_threshold_sec: int = 60,
    now: datetime | None = None,
) -> int:
    """Return 0 healthy, 1 unhealthy per contracts/health.md."""
    if snap is None:
        return 1
    if not snap.get("auth_ok"):
        return 1
    if cont:
        if snap.get("equity_coverage_pct", 0) < 95:
            return 1
        last = snap.get("last_recv_ts")
        if not last:
            return 1
        from datetime import datetime as dt

        last_ts = dt.fromisoformat(last)
        ref = now or dt.now(tz=last_ts.tzinfo)
        if (ref - last_ts).total_seconds() > stall_threshold_sec:
            return 1
        if not snap.get("streaming"):
            return 1
    return 0
