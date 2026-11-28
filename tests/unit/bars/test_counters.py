"""bars-v2 cumulative counters — FORMULAS §0.4a: a short dip is stale, not a reset."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from hypothesis import given
from hypothesis import strategies as st

from undercurrent.bars.counters import CumulativeCounter, ResetRule, load_reset_rule
from undercurrent.common.versions import MODULE_LOGIC_VERSION

T0 = datetime(2026, 11, 18, 3, 0, tzinfo=UTC)
RULE = ResetRule(min_low_frames=20, min_low_sec=60.0)


def run(values: list[tuple[float, int]], rule: ResetRule = RULE) -> tuple[int, list[int]]:
    """[(seconds, value)] → (Σ booked deltas, indexes where a real reset was confirmed)."""
    counter = CumulativeCounter(rule)
    total, resets = 0, []
    for i, (sec, value) in enumerate(values):
        if counter.observe(value, T0 + timedelta(seconds=sec)):
            resets.append(i)
        total += counter.take() or 0
    return total, resets


def test_dip_is_ignored_and_recovery_is_not_booked_twice() -> None:
    # 100 → 105 (+5), 103 stale, 105 recovery (+0), 107 (+2) = 7 = 107 − 100
    assert run([(0, 100), (1, 105), (1.001, 103), (1.01, 105), (2, 107)]) == (7, [])


def test_single_stale_frame_followed_by_a_long_silence_is_not_a_reset() -> None:
    # 2026-11-19 VRE: one stale frame, next frame 18.9 s later
    assert run([(0, 5000), (1, 4100), (19.9, 5000), (20, 5100)]) == (100, [])


def test_burst_of_low_frames_is_not_a_reset() -> None:
    burst = [(1 + i / 1000, 90) for i in range(50)]  # 50 frames within 0.05 s
    assert run([(0, 100), *burst, (2, 101)]) == (1, [])


def test_few_low_frames_over_a_long_time_are_not_a_reset() -> None:
    slow = [(100 * i, 90) for i in range(1, 6)]  # 5 frames over 400 s
    assert run([(0, 100), *slow, (600, 101)]) == (1, [])


def test_persistent_low_values_are_a_real_reset_once() -> None:
    # restart at 0 and count up: 20th low frame, 76 s after the first, confirms
    low = [(10 + 4 * i, i) for i in range(25)]
    total, resets = run([(0, 1000), *low])
    assert resets == [1 + 19]
    assert total == 24 - 19  # re-based at the confirming value; later growth counts


def test_return_to_the_high_water_mark_clears_the_streak() -> None:
    low = [(4 * i, 90) for i in range(1, 16)]
    again = [(70 + 4 * i, 90) for i in range(1, 16)]
    assert run([(0, 100), *low, (65, 100), *again])[1] == []


def test_none_changes_nothing() -> None:
    counter = CumulativeCounter(RULE)
    assert counter.observe(None, T0) is None
    assert (counter.high, counter.take()) == (None, None)


_dippy = st.lists(
    st.tuples(st.integers(0, 50), st.lists(st.integers(1, 500), max_size=5)),
    min_size=1, max_size=40,
)


@given(_dippy, st.integers(0, 10_000))
def test_flow_equals_change_of_the_running_total(
    steps: list[tuple[int, list[int]]], start: int
) -> None:
    """Any non-decreasing series with short dips: Σ flows == final − first."""
    values, total, sec = [(0.0, start)], start, 0.0
    for gain, dips in steps:
        for depth in dips:  # at most 5 stale frames, 1 ms apart
            sec += 0.001
            values.append((sec, max(0, total - depth)))
        total += gain
        sec += 1.0
        values.append((sec, total))
    assert run(values) == (total - start, [])


def test_reset_rule_is_pinned_to_the_bars_logic_version() -> None:
    """configs/dq.yaml is outside config_hash: changing the rule needs a bars bump."""
    pins = {"bars-v2": ResetRule(min_low_frames=20, min_low_sec=60.0)}
    assert load_reset_rule() == pins[MODULE_LOGIC_VERSION["bars"]]
