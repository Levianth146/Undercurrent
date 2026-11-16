from __future__ import annotations

from datetime import date

from hypothesis import given
from hypothesis import strategies as st

from undercurrent.dq.checks.core import check_stale_regress
from undercurrent.dq.state import IngestState


@given(st.lists(st.integers(min_value=0, max_value=10_000), min_size=1, max_size=40))
def test_same_sequence_same_regress_set(vols: list[int]) -> None:
    d = date(2026, 11, 16)

    def run(seq_vols: list[int]) -> list[int]:
        state = IngestState()
        flagged = []
        for i, v in enumerate(seq_vols):
            issues = check_stale_regress(
                symbol="X", session_date=d, cum_vol=v, bronze_file="f", seq=i, state=state
            )
            if issues:
                flagged.append(i)
        return flagged

    assert run(vols) == run(vols)
