"""FORMULAS §C / §0.6 — EV(slot) loader."""

from undercurrent.execution.impact import build_ev_profile


def test_flat_when_fewer_than_five_sessions() -> None:
    ev = build_ev_profile(
        prior_session_slot_vols={0: [100.0]},
        n_prior_sessions=4,
        adv20_shares=2250.0,
    )
    assert ev.flat_profile is True
    assert ev.by_slot[0] == 10.0  # 2250/225


def test_median_when_five_sessions() -> None:
    vols = {10: [100.0, 200.0, 300.0, 400.0, 500.0]}
    ev = build_ev_profile(
        prior_session_slot_vols=vols,
        n_prior_sessions=5,
        adv20_shares=2250.0,
    )
    assert ev.flat_profile is False
    assert ev.by_slot[10] == 300.0


def test_switch_at_exactly_five() -> None:
    below = build_ev_profile(
        prior_session_slot_vols={0: [1.0]},
        n_prior_sessions=5 - 1,
        adv20_shares=225.0,
    )
    at = build_ev_profile(
        prior_session_slot_vols={0: [1.0, 2.0, 3.0, 4.0, 5.0]},
        n_prior_sessions=5,
        adv20_shares=225.0,
    )
    assert below.flat_profile is True
    assert at.flat_profile is False
