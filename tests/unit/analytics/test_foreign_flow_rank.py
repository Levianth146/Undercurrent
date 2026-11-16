"""FORMULAS §A11 — tiered ranking."""

from __future__ import annotations

from undercurrent.analytics.foreign_flow import (
    AGGRESSIVE_ACCUMULATION,
    STEALTH_ACCUMULATION,
    RankRow,
    rank_equities,
)


def test_rank_tiers_and_warmup() -> None:
    rows = [
        RankRow("ZZZ", None, 1.0, 0.0, 5.0, False),
        RankRow("AAA", AGGRESSIVE_ACCUMULATION, 5.0, 0.0, 1.0, False),
        RankRow("BBB", STEALTH_ACCUMULATION, 3.0, 0.0, 2.0, False),
        RankRow("CCC", STEALTH_ACCUMULATION, 4.0, 0.0, 1.0, True),  # warmup after BBB
        RankRow("AAB", STEALTH_ACCUMULATION, 3.0, 0.0, 3.0, False),  # same S max as BBB, higher |z|
    ]
    ordered = rank_equities(rows)
    syms = [r.symbol for r in ordered]
    # STEALTH: AAB then BBB; warmup CCC; AGGRESSIVE AAA; then ZZZ
    assert syms[0] == "AAB"
    assert syms[1] == "BBB"
    assert syms[2] == "CCC"
    assert syms[3] == "AAA"
    assert syms[4] == "ZZZ"
