"""Minute mark NAV / HHI hand arithmetic."""

from decimal import Decimal

from undercurrent.risk.concentration import hhi, weights


def test_nav_hhi_hand() -> None:
    cash = Decimal("1000000")
    positions = {"VIC": Decimal("2000000"), "VNM": Decimal("1000000")}
    w = weights(cash, positions)
    nav = cash + sum(positions.values())
    # weights() are position weights over NAV (cash has no symbol key)
    assert abs(sum(w.values()) - float((nav - cash) / nav)) < 1e-9
    assert abs(hhi(w) - sum(v * v for v in w.values())) < 1e-12
    assert nav == Decimal("4000000")
    assert abs(w["VIC"] - 0.5) < 1e-12
    assert abs(w["VNM"] - 0.25) < 1e-12
