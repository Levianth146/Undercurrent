"""book_report ranking — severity → |zCR| → symbol (contracts/cli.md)."""

from __future__ import annotations

from undercurrent.analytics.book_report import rank_trap_rows


def test_rank_severity_then_abs_zcr_then_symbol() -> None:
    rows = [
        {"symbol": "VNM", "severity": "WARN", "z_cr": 4.0, "side": "BID"},
        {"symbol": "HPG", "severity": "HIGH", "z_cr": 3.1, "side": "ASK"},
        {"symbol": "AAA", "severity": "HIGH", "z_cr": 5.0, "side": "BID"},
        {"symbol": "BBB", "severity": "INFO", "z_cr": 9.0, "side": "ASK"},
        {"symbol": "HPG", "severity": "HIGH", "z_cr": 3.1, "side": "BID"},
        {"symbol": "CCC", "severity": "WARN", "z_cr": 4.0, "side": "ASK"},
    ]
    ranked = rank_trap_rows(rows)
    # HIGH first: AAA (|z|=5) then HPG×2 (|z|=3.1); same symbol → side ASC (ASK before BID)
    assert [r["symbol"] for r in ranked[:3]] == ["AAA", "HPG", "HPG"]
    assert ranked[1]["side"] == "ASK"
    assert ranked[2]["side"] == "BID"
    # WARN next: CCC and VNM both |z|=4 → CCC before VNM
    warn = [r for r in ranked if r["severity"] == "WARN"]
    assert [r["symbol"] for r in warn] == ["CCC", "VNM"]
    # INFO last
    assert ranked[-1]["severity"] == "INFO"
    assert ranked[-1]["symbol"] == "BBB"


def test_rank_abs_zcr_none_sorts_last_within_severity() -> None:
    rows = [
        {"symbol": "ZZZ", "severity": "WARN", "z_cr": None, "side": "BID"},
        {"symbol": "AAA", "severity": "WARN", "z_cr": 3.0, "side": "ASK"},
    ]
    ranked = rank_trap_rows(rows)
    assert ranked[0]["symbol"] == "AAA"
    assert ranked[1]["symbol"] == "ZZZ"
