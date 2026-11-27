"""GET /v1/portfolios hides test/scratch books from the console select."""

from __future__ import annotations

import pytest

from undercurrent.api.routers.reference import is_scratch_portfolio


@pytest.mark.parametrize("code", ["scratch_cycle", "scratch", "test_pf", "TEST_x", "Scratch2"])
def test_scratch_codes_are_hidden(code: str) -> None:
    assert is_scratch_portfolio(code)


@pytest.mark.parametrize("code", ["sim_default", "desk_a", "backtest_main"])
def test_real_books_are_listed(code: str) -> None:
    assert not is_scratch_portfolio(code)
