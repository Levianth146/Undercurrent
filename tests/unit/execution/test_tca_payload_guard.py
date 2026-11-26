"""Guard: the TCA payload may only change together with a MODULE_LOGIC["sim"] bump.

If this fails after a change under execution/ (tca.py, simulator, replay_semantics):
bump MODULE_LOGIC_VERSION["sim"] in common/versions.py, add the new pin below, and
re-lock tca_order_* with owner approval. Never edit an existing pin.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from undercurrent.common.versions import MODULE_LOGIC_VERSION
from undercurrent.execution.simulator import FillSlice
from undercurrent.execution.tca import build_tca

HCM = ZoneInfo("Asia/Ho_Chi_Minh")

# sim logic version → tca_hash of the fixture below
TCA_FIXTURE_PINS = {
    # v2 (0275973): forecast band = pretrade impact_bps inside the hashed payload
    "sim-execution-v2": "39a3507ba4f802c9e06a614e934811f499b01031f9491a41a48d310a042b2e15",
}


def _fixture_hash() -> str:
    t = datetime(2026, 11, 16, 13, 4, 38, tzinfo=HCM)
    fills = [
        FillSlice(ts=t, px=Decimal("248100"), qty=200, fee_vnd=Decimal("74.43")),
        FillSlice(ts=t, px=Decimal("248200"), qty=100, fee_vnd=Decimal("37.23")),
    ]
    rep = build_tca(
        side="BUY",
        qty=400,
        fills=fills,
        p_dec=Decimal("248050"),
        p_arr=Decimal("248050"),
        p_end=Decimal("248300"),
        status="PARTIAL_EOD",
        phantom_refused_qty=100,
        phantom_refused_vnd=Decimal("24810000"),
        forecast_impact_bps=(16.18, 30.35),
    )
    return rep.tca_hash


def test_tca_payload_pinned_per_sim_logic_version() -> None:
    live = MODULE_LOGIC_VERSION["sim"]
    assert live in TCA_FIXTURE_PINS, (
        f"MODULE_LOGIC['sim']={live!r} has no TCA fixture pin — add one (owner approval)"
    )
    assert _fixture_hash() == TCA_FIXTURE_PINS[live], (
        "TCA payload changed without a MODULE_LOGIC['sim'] bump"
    )
