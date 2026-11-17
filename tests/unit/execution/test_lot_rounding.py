"""FORMULAS §C1 — lot rounding."""

from decimal import Decimal

from undercurrent.execution.impact import lot_round_quantity


def test_buy_notional_lot_round() -> None:
    # VIC worked example: N=10e9, P_ref=248100 → Q=40300
    q = lot_round_quantity(
        side="BUY",
        notional_vnd=Decimal("10000000000"),
        quantity=None,
        p_ref=Decimal("248100"),
    )
    assert q == 40300


def test_quantity_passthrough() -> None:
    assert (
        lot_round_quantity(
            side="SELL", notional_vnd=None, quantity=1000, p_ref=Decimal("100")
        )
        == 1000
    )


def test_notional_smaller_than_lot_rounds_to_zero() -> None:
    q = lot_round_quantity(
        side="BUY",
        notional_vnd=Decimal("100"),
        quantity=None,
        p_ref=Decimal("248100"),
    )
    assert q == 0
