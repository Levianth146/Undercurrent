from decimal import Decimal

from undercurrent.risk.liquidity import liquidity_days


def test_ld() -> None:
    ld = liquidity_days(
        qty=1000,
        price=Decimal("100"),
        rho=0.1,
        adv20_vnd=Decimal("1000000"),
    )
    assert ld == 1000 * 100 / (0.1 * 1_000_000)
