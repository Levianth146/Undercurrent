"""Golden: labelled-side CUSUM run window (S=0 start) for Overview explain_vi."""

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

# symbol → (hhmm window, min window minutes, must contain)
# LPB: true S−=0 run ≈ 123 min / bán ròng ~21 tỷ (not 1-min mua ròng).
_EXPECT = (
    ("LPB", "14:22", 100, "bán ròng"),
    ("HPG", "14:25", 20, "bán ròng"),
    ("SHB", "14:25", 10, "bán ròng"),
    ("TCX", "14:25", 15, "bán ròng"),
    ("VIC", "14:25", 10, "bán ròng"),
)


@pytest.mark.parametrize(("symbol", "at", "min_mins", "needle"), _EXPECT)
def test_labelled_run_window_explain(
    symbol: str, at: str, min_mins: int, needle: str | None
) -> None:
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
    assert row is not None, f"{symbol} missing"
    alerts = list(row.get("open_alerts") or [])
    assert alerts, f"{symbol}: no open_alerts"
    best = None
    for a in alerts:
        ex = a.get("explanation") or {}
        if isinstance(ex, str):
            continue
        typ = str(a.get("alert_type") or "")
        if "DIST" not in typ.upper() and "ACCUM" not in typ.upper():
            continue
        wm = int(ex.get("window_min") or ex.get("n_bars") or 0)
        sn = float(ex.get("s_neg") or 0)
        sp = float(ex.get("s_pos") or 0)
        h_th = float(ex.get("h") or 4)
        labelled = sn if "DIST" in typ.upper() else sp
        # Invariant: no 1-bar window when CUSUM ≥ 5·h
        if labelled >= 5.0 * h_th:
            assert wm >= 5, (symbol, typ, labelled, wm, ex)
        line = str(
            a.get("explain_vi")
            or explain_alert_direction(
                symbol=symbol,
                class_code=typ,
                explanation=ex,
                lang="vi",
                session_nfv=row.get("session_nfv_vnd"),
            )
        )
        if wm >= min_mins:
            best = (wm, line, labelled, h_th, ex)
            break
        if best is None or wm > best[0]:
            best = (wm, line, labelled, h_th, ex)
    assert best is not None, f"{symbol}: no classification alert"
    wm, line, labelled, h_th, ex = best
    assert wm >= min_mins, (symbol, wm, min_mins, line, ex)
    # Plausibility: minutes ≳ CUSUM/(h·k) ballpark when S is large
    if labelled >= 5.0 * h_th:
        k = 0.5
        floor = max(5, int(labelled / (h_th * max(k, 0.1)) * 0.25))
        assert wm >= floor, (symbol, wm, floor, labelled)
        wd = abs(float(ex.get("window_dnfv_vnd") or 0))
        assert wd > 1e8, (symbol, "window ΣΔNFV too small for long run", wd, line)
    if needle:
        assert needle in line, (symbol, needle, line)
    if symbol == "LPB":
        assert "trong" in line and "phút" in line
        assert "bán ròng" in line
        assert "1 phút" not in line
        assert wm >= 100
        # ~20,94 tỷ from true S−=0 run (FORMULAS §A4/§A6)
        assert "20," in line or "20." in line or "21," in line
