"""Property: RoomAsOf equals a brute force over updates received strictly before bar end."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from hypothesis import given
from hypothesis import strategies as st

from undercurrent.engine.room_asof import RoomAsOf

OPEN = datetime(2026, 11, 16, 2, 15, tzinfo=UTC)
_value = st.one_of(st.none(), st.integers(0, 1_000_000))
# ascending arrival times in µs; whole-minute offsets are generated on purpose
_offset = st.one_of(
    st.integers(0, 600_000_000), st.integers(0, 10).map(lambda m: m * 60_000_000)
)
_updates = st.lists(st.tuples(_offset, _value, _value), max_size=40).map(
    lambda rows: sorted(rows, key=lambda r: r[0])
)


@given(_updates)
def test_room_matches_brute_force(updates: list[tuple[int, int | None, int | None]]) -> None:
    room = RoomAsOf()
    for offset, remaining, total in updates:
        room.observe("X", OPEN + timedelta(microseconds=offset),
                     remaining=remaining, total=total)
    for m in range(12):
        end = OPEN + timedelta(minutes=m)
        seen = [u for u in updates if OPEN + timedelta(microseconds=u[0]) < end]
        remaining = next((float(u[1]) for u in reversed(seen) if u[1] is not None), None)
        total = next((float(u[2]) for u in reversed(seen) if u[2] is not None), None)
        assert room.at("X", end) == (remaining, total)
