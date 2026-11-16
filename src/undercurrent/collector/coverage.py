"""Coverage tracker — SUB_MISSING and futures stream fallback."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta


@dataclass
class CoverageTracker:
    expected_equity_keys: set[str] = field(default_factory=set)
    seen_equity_keys: set[str] = field(default_factory=set)
    expected_futures_keys: set[str] = field(default_factory=set)
    seen_futures_keys: set[str] = field(default_factory=set)
    cont_deadline: datetime | None = None
    futures_fallback_active: bool = False
    _missing_resent: set[str] = field(default_factory=set)
    window_sec: int = 60

    def reset_window(self, now: datetime) -> None:
        self.seen_equity_keys.clear()
        self.seen_futures_keys.clear()
        self._missing_resent.clear()
        self.cont_deadline = now + timedelta(seconds=self.window_sec)
        self.futures_fallback_active = False

    def note_key(self, key: str | None, *, is_future: bool = False) -> None:
        if not key:
            return
        if is_future or key in self.expected_futures_keys:
            self.seen_futures_keys.add(key)
            # Futures arriving on stockInfo → stream path; stop REST fallback.
            self.futures_fallback_active = False
        if key in self.expected_equity_keys:
            self.seen_equity_keys.add(key)

    def equity_coverage_pct(self) -> float:
        if not self.expected_equity_keys:
            return 100.0
        return 100.0 * len(self.seen_equity_keys & self.expected_equity_keys) / len(
            self.expected_equity_keys
        )

    def missing_equities(self, now: datetime, *, cont: bool) -> list[str]:
        if not cont or self.cont_deadline is None or now < self.cont_deadline:
            return []
        missing = sorted(self.expected_equity_keys - self.seen_equity_keys)
        return missing

    def should_resend_batch(self, missing: list[str]) -> list[str]:
        """Return keys that still need a one-shot re-sub."""
        to_send = [k for k in missing if k not in self._missing_resent]
        self._missing_resent.update(to_send)
        return to_send

    def futures_silent(self, now: datetime, *, cont: bool) -> bool:
        if not cont or self.cont_deadline is None or now < self.cont_deadline:
            return False
        if not self.expected_futures_keys:
            return False
        return not (self.seen_futures_keys & self.expected_futures_keys)
