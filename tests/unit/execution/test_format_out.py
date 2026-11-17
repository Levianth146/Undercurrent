from decimal import Decimal

from undercurrent.execution.format_out import fmt_bps, fmt_pct, fmt_price, fmt_vnd


def test_formatters() -> None:
    assert fmt_price(Decimal("248289.333")) == "248289.33"
    assert fmt_vnd(Decimal("1862170000.4")) == "1862170000"
    assert fmt_bps(12.345) == 12.35
    assert fmt_pct(0.186104) == 0.1861
