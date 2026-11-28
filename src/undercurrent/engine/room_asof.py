"""Foreign room as of a bar end (FORMULAS §A7, foreign-flow-v6).

Module A runs after the whole day has been streamed, so room updates are kept with
their time. One entry per symbol and minute: memory is bounded by the session
length, not by the number of updates.
"""

from __future__ import annotations

from bisect import bisect_left
from datetime import UTC, datetime, timedelta

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_MINUTE = timedelta(minutes=1)
RoomState = tuple[float | None, float | None]  # (remaining, total), shares


class RoomAsOf:
    """symbol → room state after the last update of each minute with updates."""

    def __init__(self) -> None:
        self._minutes: dict[str, list[int]] = {}
        self._states: dict[str, list[RoomState]] = {}

    def observe(
        self, symbol: str, ts: datetime, *, remaining: float | None, total: float | None
    ) -> None:
        """Record an update received at ``ts``. None keeps the previous value.

        Updates are expected in time order. An older one is filed under the latest
        minute, so it can only become visible later, never earlier.
        """
        if remaining is None and total is None:
            return
        minutes = self._minutes.setdefault(symbol, [])
        states = self._states.setdefault(symbol, [])
        previous: RoomState = states[-1] if states else (None, None)
        state: RoomState = (
            previous[0] if remaining is None else float(remaining),
            previous[1] if total is None else float(total),
        )
        minute = (ts - _EPOCH) // _MINUTE
        if minutes and minute <= minutes[-1]:
            states[-1] = state
        else:
            minutes.append(minute)
            states.append(state)

    def at(self, symbol: str, bar_end: datetime) -> RoomState:
        """State from updates received strictly before ``bar_end`` (a whole minute).

        (None, None) before the first update of the session; no prior-session value.
        """
        minute, rest = divmod(bar_end - _EPOCH, _MINUTE)
        if rest:
            msg = f"bar_end must be a whole minute, got {bar_end.isoformat()}"
            raise ValueError(msg)
        i = bisect_left(self._minutes.get(symbol, []), minute)
        return self._states[symbol][i - 1] if i else (None, None)

    def size(self) -> int:
        """Stored entries (for memory tests)."""
        return sum(len(m) for m in self._minutes.values())
