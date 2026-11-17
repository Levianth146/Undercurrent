"""FORMULAS §S1 — ΔV_market between accepted snaps."""

from undercurrent.execution.simulator import delta_v_market


def test_delta_v_non_negative() -> None:
    assert delta_v_market(cum0=100, cum1=150) == 50
    assert delta_v_market(cum0=150, cum1=100) == 0
    assert delta_v_market(cum0=100, cum1=100) == 0
