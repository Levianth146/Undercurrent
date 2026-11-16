"""FORMULAS §A8 — day NFV finished vs provisional."""

from __future__ import annotations

from undercurrent.analytics.foreign_flow import provisional_nfv_d, za_day_nfv_finished


def test_finished_ssi() -> None:
    assert za_day_nfv_finished(1_000.0, 400.0) == 600.0


def test_provisional_with_seed() -> None:
    # ΣΔNFV=500; seed vol net=10; VWAP_first=20 → seed=200; total=700
    nfv, flag = provisional_nfv_d(
        500.0, seed_buy_vol=15.0, seed_sell_vol=5.0, vwap_first=20.0
    )
    assert flag == "PROVISIONAL"
    assert nfv == 700.0
