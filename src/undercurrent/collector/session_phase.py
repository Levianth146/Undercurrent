"""Session phase helpers from configs/market_rules.yaml (Asia/Ho_Chi_Minh)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import yaml

HCM = ZoneInfo("Asia/Ho_Chi_Minh")
CONT_PHASES = frozenset({"CONT_AM", "CONT_PM"})
LO_ALIASES = frozenset({"LO", "CONT", "CONT_AM", "CONT_PM"})
# marketSession FU statuses that arm the periodic OI REST poll
FU_OI_POLL_STATUSES = frozenset({"ATO", "LO", "ATC"}) | LO_ALIASES
FU_OI_CLOCK_START = time(8, 45)
FU_OI_CLOCK_END = time(14, 45)


def _parse_hhmm(s: str) -> time:
    hh, mm = s.split(":")
    return time(int(hh), int(mm))


@dataclass(frozen=True)
class PhaseWindow:
    name: str
    start: time
    end: time


@dataclass
class SessionPhaseBook:
    timezone: ZoneInfo
    sessions: dict[str, list[PhaseWindow]]
    continuous_phases: frozenset[str]
    holidays: frozenset[date] = field(default_factory=frozenset)

    @classmethod
    def from_yaml(cls, path: str | Path) -> SessionPhaseBook:
        raw: dict[str, Any] = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        tz = ZoneInfo(str(raw.get("timezone") or "Asia/Ho_Chi_Minh"))
        continuous = frozenset(raw.get("continuous_phases") or ["CONT_AM", "CONT_PM"])
        holidays = frozenset(
            date.fromisoformat(str(d)) for d in (raw.get("holidays") or [])
        )
        sessions: dict[str, list[PhaseWindow]] = {}
        for market, rows in (raw.get("sessions") or {}).items():
            windows: list[PhaseWindow] = []
            for row in rows:
                name, start, end = row[0], row[1], row[2]
                windows.append(PhaseWindow(str(name), _parse_hhmm(start), _parse_hhmm(end)))
            sessions[str(market)] = windows
        return cls(
            timezone=tz,
            sessions=sessions,
            continuous_phases=continuous,
            holidays=holidays,
        )

    def is_trading_day(self, ts: datetime) -> bool:
        local = ts.astimezone(self.timezone)
        if local.weekday() >= 5:  # Saturday=5, Sunday=6
            return False
        return local.date() not in self.holidays

    def phase_at(self, market: str, ts: datetime) -> str | None:
        if not self.is_trading_day(ts):
            return None
        local = ts.astimezone(self.timezone).time()
        key = "FUTURE" if market in {"FU", "FUTURE"} else market
        for w in self.sessions.get(key, []):
            if w.start <= local < w.end:
                return w.name
        return None

    def coverage_slot(self, ts: datetime) -> str | None:
        """HOSE continuous slot used to arm/re-arm coverage windows."""
        phase = self.phase_at("HOSE", ts)
        if phase in self.continuous_phases:
            return phase
        return None

    def should_arm_coverage(self, ts: datetime) -> bool:
        return self.coverage_slot(ts) is not None

    def arm_from_market_status(self, status: str | None) -> bool:
        if not status:
            return False
        return status.upper() in LO_ALIASES or status.upper() in self.continuous_phases

    def fu_oi_poll_active(self, ts: datetime, *, fu_market_status: str | None) -> bool:
        """True while FU is ATO/LO/ATC (stream status), else weekday clock 08:45–14:45."""
        if fu_market_status:
            return fu_market_status.upper() in FU_OI_POLL_STATUSES
        if not self.is_trading_day(ts):
            return False
        local = ts.astimezone(self.timezone).time()
        return FU_OI_CLOCK_START <= local < FU_OI_CLOCK_END


def is_continuous(phase: str | None) -> bool:
    return phase in CONT_PHASES
