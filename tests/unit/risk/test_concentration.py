from decimal import Decimal

from undercurrent.risk.concentration import hhi, top_k, weights


def test_weights_hhi_topk() -> None:
    pos = {"A": Decimal("50"), "B": Decimal("30"), "C": Decimal("20")}
    w = weights(Decimal("0"), pos)
    assert abs(sum(w.values()) - 1.0) < 1e-9
    assert abs(hhi(w) - (0.25 + 0.09 + 0.04)) < 1e-9
    assert abs(top_k(w, 2) - 0.8) < 1e-9
