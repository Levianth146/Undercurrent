"""FORMULAS §C6b — INVALID_INPUT / UNSUPPORTED_SYMBOL."""

from decimal import Decimal

import pytest

from undercurrent.execution.pretrade import PretradeError, validate_request


def test_both_notional_and_qty() -> None:
    with pytest.raises(PretradeError) as ei:
        validate_request(
            symbol="VIC",
            side="BUY",
            notional_vnd=Decimal("1"),
            quantity=100,
        )
    assert ei.value.code == "INVALID_INPUT"


def test_futures() -> None:
    with pytest.raises(PretradeError) as ei:
        validate_request(
            symbol="VN30F1M",
            side="BUY",
            notional_vnd=Decimal("1e9"),
            quantity=None,
            is_future=True,
        )
    assert ei.value.code == "UNSUPPORTED_SYMBOL"
    assert ei.value.reason == "FUTURES_OUT_OF_SCOPE"


def test_not_in_universe() -> None:
    with pytest.raises(PretradeError) as ei:
        validate_request(
            symbol="AAA",
            side="BUY",
            notional_vnd=Decimal("1e9"),
            quantity=None,
            universe=["VIC"],
        )
    assert ei.value.reason == "NOT_IN_UNIVERSE"
