"""Cumulative exchange counters as monotone series — FORMULAS §0.4a (bars-v2).

NEO replicas publish a lower value for a moment and then recover. Such a dip is stale,
not a reset: flows are increments of the running maximum. Event time only.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import yaml

_CONFIG = Path(__file__).resolve().parents[3] / "configs" / "dq.yaml"


@dataclass(frozen=True, slots=True)
class ResetRule:
    """A real reset needs both: consecutive low frames and seconds spent below."""

    min_low_frames: int
    min_low_sec: float


def load_reset_rule(path: Path = _CONFIG) -> ResetRule:
    """``counter_reset`` block of configs/dq.yaml."""
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))["counter_reset"]
    return ResetRule(int(raw["min_low_frames"]), float(raw["min_low_sec"]))


@dataclass(frozen=True, slots=True)
class CounterReset:
    high_water: float
    new_value: float
    low_frames: int
    low_sec: float


class CumulativeCounter[N: (int, float)]:
    """One counter of one symbol for one session (shares, contracts or VND).

    ``high`` is the monotone series; ``booked`` is how much of it is already in a bar
    or belongs to the seed. The first value seen is the seed.
    """

    __slots__ = ("_low_frames", "_low_since", "_rule", "booked", "high")

    def __init__(self, rule: ResetRule) -> None:
        self._rule = rule
        self.high: N | None = None
        self.booked: N | None = None
        self._low_since: datetime | None = None
        self._low_frames = 0

    def observe(self, value: N | None, ts: datetime) -> CounterReset | None:
        """Take one frame's value. Returns the reset it confirms, if any."""
        if value is None:
            return None
        if self.high is None:
            self.high = self.booked = value
            return None
        if value >= self.high:
            self.high = value
            self._low_since, self._low_frames = None, 0
            return None
        if self._low_since is None:
            self._low_since = ts
        self._low_frames += 1
        low_sec = (ts - self._low_since).total_seconds()
        if self._low_frames < self._rule.min_low_frames or low_sec < self._rule.min_low_sec:
            return None
        reset = CounterReset(self.high, value, self._low_frames, low_sec)
        self.high = self.booked = value
        self._low_since, self._low_frames = None, 0
        return reset

    def take(self) -> N | None:
        """Book and return the increase since the last booking (never negative)."""
        if self.high is None or self.booked is None:
            return None
        delta = self.high - self.booked
        self.booked = self.high
        return delta
