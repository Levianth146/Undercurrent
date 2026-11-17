"""FORMULAS §C5 — schedule."""

from undercurrent.execution.impact import build_ev_profile, schedule


def test_minutes_at_participation() -> None:
    ev = build_ev_profile(
        prior_session_slot_vols={i: [1000.0] for i in range(10)},
        n_prior_sessions=5,
        adv20_shares=100_000,
    )
    s = schedule(Q=500, rho=0.1, ev=ev, start_slot=0, adv20_shares=100_000)
    # cap per minute = 0.1*1000=100 → 5 minutes
    assert s.minutes == 5
    assert "FLAT_PROFILE" not in s.flags


def test_multi_day_and_flat() -> None:
    ev = build_ev_profile(
        prior_session_slot_vols={},
        n_prior_sessions=0,
        adv20_shares=1000.0,
    )
    s = schedule(
        Q=10_000_000,
        rho=0.1,
        ev=ev,
        start_slot=200,
        remaining_slots=5,
        adv20_shares=1000.0,
    )
    assert "MULTI_DAY" in s.flags
    assert "FLAT_PROFILE" in s.flags
    assert s.days is not None
