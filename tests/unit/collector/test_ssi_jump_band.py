from __future__ import annotations

from datetime import date
from pathlib import Path

from undercurrent.collector.ssi_report import find_jumps, load_market_rules, price_band


def test_jump_uses_config_band_not_hardcoded_8pct() -> None:
    rules = load_market_rules(Path("configs/market_rules.yaml"))
    band = price_band(rules, "HOSE") + 0.005
    assert abs(band - 0.075) < 1e-9
    # 6% move should NOT flag on HOSE (7%+0.5pp)
    rows = {
        ("AAA", date(2026, 1, 2)): {"close_price": 100},
        ("AAA", date(2026, 1, 3)): {"close_price": 106},
    }
    assert find_jumps(rows, rules=rules, exchange="HOSE") == []
    # 8% move SHOULD flag
    rows2 = {
        ("AAA", date(2026, 1, 2)): {"close_price": 100},
        ("AAA", date(2026, 1, 3)): {"close_price": 108},
    }
    jumps = find_jumps(rows2, rules=rules, exchange="HOSE")
    assert len(jumps) == 1
    assert jumps[0].code == "JUMP_EXCEEDS_BAND"
    assert jumps[0].band == band


def test_jump_skips_indexes_when_equity_filter_set() -> None:
    rules = load_market_rules(Path("configs/market_rules.yaml"))
    rows = {
        ("VNINDEX", date(2026, 1, 2)): {"close_price": 1000},
        ("VNINDEX", date(2026, 1, 3)): {"close_price": 1200},
        ("AAA", date(2026, 1, 2)): {"close_price": 100},
        ("AAA", date(2026, 1, 3)): {"close_price": 108},
    }
    jumps = find_jumps(
        rows, rules=rules, exchange="HOSE", equity_symbols={"AAA"}
    )
    assert len(jumps) == 1
    assert jumps[0].symbol == "AAA"
