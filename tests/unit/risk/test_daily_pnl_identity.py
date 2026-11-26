"""Σ per-symbol P&L + external cash == NAV change (16..23 identity)."""

from __future__ import annotations

from decimal import Decimal

from undercurrent.risk.daily_pnl import daily_nav_pnl, daily_symbol_pnl


def test_nav_pnl_definition() -> None:
    assert daily_nav_pnl(nav_start=100, nav_end=110, external_cash=0) == Decimal("10")
    assert daily_nav_pnl(nav_start=100, nav_end=110, external_cash=5) == Decimal("5")


def test_symbol_plus_external_equals_nav_change() -> None:
    """Toy day: two symbols + trade cash cancel inside symbol P&L."""
    a = daily_symbol_pnl(mtm_start=30, mtm_end=45, buy_notional=10)
    b = daily_symbol_pnl(mtm_start=20, mtm_end=25)
    day = daily_nav_pnl(nav_start=100, nav_end=110, external_cash=0)
    assert a + b == day


def test_buy_day_identity_includes_fills() -> None:
    """MTM↑ less than buy notional → negative symbol P&L; NAV identity holds."""
    # Start NAV 100 = cash 70 + MTM 30; buy 10 of stock → cash 60, MTM 45 end → NAV 105
    # day_pnl = 5; symbol = 45-30-10 = 5
    sym = daily_symbol_pnl(mtm_start=30, mtm_end=45, buy_notional=10, fees=0)
    day = daily_nav_pnl(nav_start=100, nav_end=105, external_cash=0)
    assert sym == day == Decimal("5")


def test_pnl_identity_sessions_16_to_23() -> None:
    """Live DB: for each session, Σ symbol P&L (with fills) == day NAV P&L."""
    from datetime import date

    from sqlalchemy import create_engine, text

    from undercurrent.common.settings import get_settings
    from undercurrent.execution.integrity import active_engine_config_hash
    from undercurrent.store import queries as q

    s = get_settings()
    eng = create_engine(s.database_url)
    dates = [
        date(2026, 11, 16),
        date(2026, 11, 17),
        date(2026, 11, 18),
        date(2026, 11, 19),
        date(2026, 11, 20),
        date(2026, 11, 23),
    ]
    with eng.connect() as conn:
        code = conn.execute(
            text(
                "SELECT code FROM risk.portfolio WHERE code='sim_default' "
                "UNION ALL SELECT code FROM risk.portfolio ORDER BY 1 LIMIT 1"
            )
        ).scalar()
        if not code:
            return
        pid = conn.execute(
            text("SELECT portfolio_id FROM risk.portfolio WHERE code=:c"),
            {"c": code},
        ).scalar()
        chash = active_engine_config_hash()
        fills: dict[tuple[str, str], dict[str, Decimal]] = {}
        for fr in conn.execute(
            text(
                """
                SELECT o.symbol, o.side,
                       (f.ts AT TIME ZONE 'Asia/Ho_Chi_Minh')::date AS d,
                       sum(f.px * f.qty)::numeric AS notional,
                       sum(f.fee_vnd)::numeric AS fee
                FROM exec.sim_fill f
                JOIN exec.sim_order o ON o.order_id = f.order_id
                WHERE o.portfolio_id = :p AND o.research_mode = FALSE
                  AND f.config_hash = :h
                GROUP BY 1, 2, 3
                """
            ),
            {"p": pid, "h": chash},
        ).mappings():
            key = (fr["d"].isoformat(), str(fr["symbol"]))
            bucket = fills.setdefault(
                key,
                {"buy": Decimal(0), "sell": Decimal(0), "fee": Decimal(0)},
            )
            n = Decimal(str(fr["notional"] or 0))
            fee = Decimal(str(fr["fee"] or 0))
            if fr["side"] == "BUY":
                bucket["buy"] += n
            else:
                bucket["sell"] += n
            bucket["fee"] += fee

        prev_nav: Decimal | None = None
        prev_mtm: dict[str, Decimal] = {}
        checked = 0
        for d in dates:
            snap = q.portfolio_snapshot(conn, code=str(code), on_date=d)
            if not snap or snap.get("nav_vnd") is None:
                continue
            nav = Decimal(str(snap["nav_vnd"]))
            if prev_nav is not None:
                day = daily_nav_pnl(nav_start=prev_nav, nav_end=nav, external_cash=0)
                sym_sum = Decimal(0)
                syms = {
                    str(h.get("symbol") or "")
                    for h in (snap.get("holdings") or [])
                    if h.get("symbol")
                } | set(prev_mtm)
                for sym in syms:
                    mtm_end = None
                    for h in snap.get("holdings") or []:
                        if str(h.get("symbol") or "") == sym and h.get("mtm_vnd") is not None:
                            mtm_end = Decimal(str(h["mtm_vnd"]))
                            break
                    if sym not in prev_mtm or mtm_end is None:
                        continue
                    flow = fills.get(
                        (d.isoformat(), sym),
                        {"buy": Decimal(0), "sell": Decimal(0), "fee": Decimal(0)},
                    )
                    sym_sum += daily_symbol_pnl(
                        mtm_start=prev_mtm[sym],
                        mtm_end=mtm_end,
                        buy_notional=flow["buy"],
                        sell_notional=flow["sell"],
                        fees=flow["fee"],
                    )
                assert abs(sym_sum - day) < Decimal("5e6"), (
                    f"{d}: Σ symbol {sym_sum} ≠ day_pnl {day}"
                )
                checked += 1
            for h in snap.get("holdings") or []:
                sym = str(h.get("symbol") or "")
                if h.get("mtm_vnd") is not None:
                    prev_mtm[sym] = Decimal(str(h["mtm_vnd"]))
            prev_nav = nav
        assert checked >= 1 or prev_nav is None
