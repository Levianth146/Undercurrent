"""FORMULAS §S3 TCA + open-loop note + hash stability."""

from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from undercurrent.execution.simulator import FillSlice
from undercurrent.execution.tca import OPEN_LOOP_BIAS_NOTE, build_tca

HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def test_tca_hash_stable_and_open_loop_note() -> None:
    fills = [
        FillSlice(
            ts=datetime(2026, 11, 16, 13, 5, tzinfo=HCM),
            px=Decimal("101"),
            qty=100,
            fee_vnd=Decimal("15.15"),
            bronze_ref="bronze:x",
        )
    ]
    kwargs = dict(
        side="BUY",
        qty=200,
        fills=fills,
        p_dec=Decimal("100"),
        p_arr=Decimal("100"),
        p_end=Decimal("102"),
        status="PARTIAL_EOD",
        phantom_refused_qty=50,
        phantom_refused_vnd=Decimal("5150"),
        forecast_impact_bps=(16.18, 30.34),
        forecast_result_hash="abc",
    )
    a = build_tca(**kwargs)  # type: ignore[arg-type]
    b = build_tca(**kwargs)  # type: ignore[arg-type]
    assert a.tca_hash == b.tca_hash
    assert a.open_loop_bias_note == OPEN_LOOP_BIAS_NOTE
    assert a.IS_bps is not None
    assert a.Opp_bps != 0.0
    assert "bronze:x" in a.bronze_refs
