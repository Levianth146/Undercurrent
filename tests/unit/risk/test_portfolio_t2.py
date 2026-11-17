"""T+2 trading calendar settle."""

from datetime import date

from undercurrent.market_rules import add_trading_days, settle_date


def test_settle_across_holiday() -> None:
    # 2026-04-30 and 2026-05-01 are holidays in market_rules.yaml
    trade = date(2026, 4, 29)  # Wed
    # T+2 trading days skip Thu 30 and Fri 1 → Mon 4?
    # Apr 29 Wed → day1 Apr 28? No: advance from 29: next trading after 29
    # 30 holiday, 1 holiday, 2 Sat, 3 Sun, 4 Mon = first, 5 Tue = second
    s = settle_date(trade)
    assert s == date(2026, 5, 5)
    assert add_trading_days(trade, 2) == s
