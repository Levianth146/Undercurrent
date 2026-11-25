"""DQ HOLDING_WEIGHT_BREACH when a holding exceeds post_trade_weight.reject."""

from __future__ import annotations

from datetime import date
from unittest.mock import MagicMock

from undercurrent.dq.checks.sim_ledger import check_holding_weight_breach


def test_holding_weight_breach_flags_over_cap(monkeypatch) -> None:
    snap = {
        "holdings": [
            {
                "symbol": "VIC",
                "qty": 90_000,
                "weight": 0.418,
                "mtm_vnd": "22000000000",
            },
            {"symbol": "HPG", "qty": 20_000, "weight": 0.05, "mtm_vnd": "500000000"},
        ]
    }

    def _snap(_conn, *, code, on_date):  # noqa: ANN001
        assert code == "sim_default"
        assert on_date == date(2026, 11, 20)
        return snap

    monkeypatch.setattr(
        "undercurrent.store.queries.portfolio_snapshot",
        _snap,
    )
    issues = check_holding_weight_breach(MagicMock(), session_date=date(2026, 11, 20))
    assert len(issues) == 1
    assert issues[0].issue_type == "HOLDING_WEIGHT_BREACH"
    assert issues[0].symbol == "VIC"
    assert float(issues[0].details["weight"]) == 0.418
    assert float(issues[0].details["reject_cap"]) == 0.30


def test_holding_weight_ok_under_cap(monkeypatch) -> None:
    monkeypatch.setattr(
        "undercurrent.store.queries.portfolio_snapshot",
        lambda *_a, **_k: {
            "holdings": [{"symbol": "VIC", "weight": 0.21, "qty": 10_000, "mtm_vnd": "1"}]
        },
    )
    assert check_holding_weight_breach(MagicMock(), session_date=date(2026, 11, 19)) == []
