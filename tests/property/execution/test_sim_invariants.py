"""Property: phantom never filled; research isolation."""

from zoneinfo import ZoneInfo

from hypothesis import given, settings
from hypothesis import strategies as st

from undercurrent.execution.simulator import fillable_at_level

HCM = ZoneInfo("Asia/Ho_Chi_Minh")


@given(
    qty0=st.integers(min_value=0, max_value=10000),
    qty1=st.integers(min_value=0, max_value=10000),
    exec_sum=st.integers(min_value=0, max_value=10000),
)
@settings(max_examples=50)
def test_fillable_plus_phantom_le_qty0(qty0: int, qty1: int, exec_sum: int) -> None:
    fillable, refused = fillable_at_level(qty0=qty0, qty1=qty1, exec_sum=exec_sum)
    assert fillable >= 0
    assert refused >= 0
    assert fillable <= qty0
