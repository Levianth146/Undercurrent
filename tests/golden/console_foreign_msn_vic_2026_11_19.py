"""Golden: DIST labelled-side CUSUM run → bán ròng (S=0 start, not 1-bar flip)."""

from __future__ import annotations

from datetime import date

import pytest

from undercurrent.api.insight.direction import (
    enrich_ranking_alert_explains,
    explain_alert_direction,
)
from undercurrent.execution.integrity import active_engine_config_hash
from undercurrent.store import queries as q
from undercurrent.store.db import make_engine


@pytest.mark.parametrize(
    ("symbol", "at", "min_wm"),
    [
        ("MSN", "14:25", 30),
        ("VIC", "14:25", 10),
    ],
)
def test_dist_labelled_run_ban_rong(symbol: str, at: str, min_wm: int) -> None:
    h = active_engine_config_hash()
    eng = make_engine()
    with eng.connect() as conn:
        rows, _ = q.foreign_ranking(
            conn,
            session_date=date(2026, 11, 19),
            config_hash=h,
            at_minute=at,
            limit=100,
        )
    rows = enrich_ranking_alert_explains(list(rows))
    by = {str(r.get("symbol")): r for r in rows}
    row = by.get(symbol)
    assert row is not None, f"{symbol} missing from ranking"
    found = False
    for a in row.get("open_alerts") or []:
        typ = str(a.get("alert_type") or "")
        if "DIST" not in typ.upper():
            continue
        ex = a.get("explanation") or {}
        if isinstance(ex, str):
            continue
        n = int(ex.get("window_min") or ex.get("n_bars") or 0)
        w = ex.get("window_dnfv_vnd")
        if w is None or n < min_wm:
            continue
        amt = float(w)
        assert amt < 0, (symbol, "DIST labelled run ΣΔNFV should be sell", amt, n)
        line = str(
            a.get("explain_vi")
            or explain_alert_direction(
                symbol=symbol, class_code=typ, explanation=ex, lang="vi"
            )
        )
        assert "bán ròng" in line, line
        assert "1 phút" not in line
        sn = float(ex.get("s_neg") or 0)
        h_th = float(ex.get("h") or 4)
        if sn >= 5.0 * h_th:
            assert n >= 5, (symbol, n, sn)
        found = True
        break
    assert found, f"{symbol}: no DIST open alert with labelled run ≥{min_wm} min at {at}"
