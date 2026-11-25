"""Live portfolio re-checks at sim submit (F007 ledger; pretrade supplies impact only)."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal, cast

from sqlalchemy.engine import Connection

from undercurrent.execution.pretrade import (
    LimitCheck,
    LimitsConfig,
    PretradeResult,
    Severity,
    load_limits,
    post_trade_weight_inputs,
)
from undercurrent.execution.simulator import p_hat_hi
from undercurrent.risk.concentration import hhi, top_k
from undercurrent.risk.liquidity import liquidity_days
from undercurrent.risk.marks import load_holding_marks
from undercurrent.risk.portfolio import PortfolioView
from undercurrent.risk.portfolio_ledger import load_provider_for_session
from undercurrent.store import repositories as repos

_PORTFOLIO_NAMES = frozenset(
    {
        "SELF_CROSS",
        "CASH",
        "SELLABLE",
        "RESTRICTED",
        "POST_TRADE_WEIGHT",
        "POST_TRADE_HHI",
        "POST_TRADE_TOP3",
        "LIQUIDITY_DAYS",
    }
)
_SEV_RANK = {"PASS": 0, "WARN": 1, "REJECT": 2}


def _check(
    name: str,
    severity: str,
    measured: Any,
    threshold: Any,
    reason: str,
) -> LimitCheck:
    return LimitCheck(
        name=name,
        severity=severity,  # type: ignore[arg-type]
        measured=measured,
        threshold=threshold,
        reason=reason,
    )


def _worst(checks: list[LimitCheck]) -> str:
    return max((c.severity for c in checks), key=lambda s: _SEV_RANK[s], default="PASS")


def portfolio_checks_live(
    *,
    side: Literal["BUY", "SELL"],
    symbol: str,
    Q: int,
    mid: Decimal,
    impact_hi_bps: float,
    fees: Any,
    portfolio: PortfolioView | None,
    opposite_working: bool,
) -> list[LimitCheck]:
    """FORMULAS §S1b/§S1c — CASH (with reserves), SELLABLE, RESTRICTED, SELF_CROSS."""
    checks: list[LimitCheck] = [
        _check(
            "SELF_CROSS",
            "REJECT" if opposite_working else "PASS",
            opposite_working,
            False,
            "opposite-side WORKING user order" if opposite_working else "no opposite WORKING",
        )
    ]
    if portfolio is None:
        for name in ("RESTRICTED", "CASH", "SELLABLE"):
            checks.append(_check(name, "REJECT", None, None, "PORTFOLIO_MISSING"))
        return checks

    if symbol.upper() in {r.upper() for r in portfolio.restricted}:
        checks.append(
            _check("RESTRICTED", "REJECT", symbol, list(portfolio.restricted), "restricted")
        )
    else:
        checks.append(
            _check("RESTRICTED", "PASS", symbol, list(portfolio.restricted), "not restricted")
        )

    ph = p_hat_hi(mid_dec=mid, side=side, i_hi_bps=impact_hi_bps)
    fee = fees.buy_fee_rate if side == "BUY" else fees.sell_fee_rate + fees.sell_tax_rate
    if side == "BUY":
        need = Decimal(Q) * ph * (Decimal(1) + Decimal(str(fee)))
        avail = portfolio.available_cash
        ok = avail >= need
        checks.append(
            _check(
                "CASH",
                "PASS" if ok else "REJECT",
                float(avail),
                float(need),
                "available_cash vs Q·P̂·(1+fee)",
            )
        )
        checks.append(_check("SELLABLE", "PASS", None, None, "N/A for BUY"))
    else:
        sellable = portfolio.sellable(symbol)
        ok = sellable >= Q
        checks.append(
            _check(
                "SELLABLE",
                "PASS" if ok else "REJECT",
                sellable,
                Q,
                "sellable = settled − reserved",
            )
        )
        checks.append(_check("CASH", "PASS", float(portfolio.cash_vnd), None, "N/A for SELL"))
    return checks


def _wr(measured: float, band: Any) -> str:
    if measured >= float(band.reject):
        return "REJECT"
    if measured >= float(band.warn):
        return "WARN"
    return "PASS"


def concentration_checks_live(
    *,
    side: Literal["BUY", "SELL"],
    symbol: str,
    Q: int,
    mid: Decimal,
    impact_hi_bps: float,
    fees: Any,
    portfolio: PortfolioView | None,
    marks: dict[str, Decimal],
    limits: LimitsConfig,
    adv20_vnd: Decimal | None,
) -> list[LimitCheck]:
    """FORMULAS §C6 — POST_TRADE_WEIGHT / HHI / Top3 / LIQUIDITY_DAYS on live ledger."""
    if portfolio is None:
        return [
            _check(n, "REJECT", None, None, "PORTFOLIO_MISSING")
            for n in (
                "POST_TRADE_WEIGHT",
                "POST_TRADE_HHI",
                "POST_TRADE_TOP3",
                "LIQUIDITY_DAYS",
            )
        ]
    fee = fees.buy_fee_rate if side == "BUY" else fees.sell_fee_rate + fees.sell_tax_rate
    ph = p_hat_hi(mid_dec=mid, side=side, i_hi_bps=impact_hi_bps)
    pt = post_trade_weight_inputs(
        portfolio=portfolio,
        symbol=symbol,
        side=side,
        Q=Q,
        mid=mid,
        marks=marks,
        p_hat=ph,
        fee_rate=Decimal(str(fee)),
    )
    out: list[LimitCheck] = [
        _check(
            "POST_TRADE_WEIGHT",
            _wr(pt.weight, limits.post_trade_weight),
            pt.weight,
            limits.post_trade_weight.model_dump(),
            "post-trade weight (existing+working+new)",
        ),
        _check(
            "POST_TRADE_HHI",
            _wr(hhi(pt.weights_map), limits.post_trade_hhi),
            hhi(pt.weights_map),
            limits.post_trade_hhi.model_dump(),
            "HHI",
        ),
        _check(
            "POST_TRADE_TOP3",
            _wr(top_k(pt.weights_map, 3), limits.post_trade_top3),
            top_k(pt.weights_map, 3),
            limits.post_trade_top3.model_dump(),
            "top3",
        ),
    ]
    if adv20_vnd and adv20_vnd > 0:
        ld = liquidity_days(
            qty=pt.post_qty, price=mid, rho=limits.participation_rate, adv20_vnd=adv20_vnd
        )
        if ld is None:
            out.append(_check("LIQUIDITY_DAYS", "REJECT", None, None, "DATA_MISSING"))
        else:
            out.append(
                _check(
                    "LIQUIDITY_DAYS",
                    _wr(ld, limits.liquidity_days),
                    ld,
                    limits.liquidity_days.model_dump(),
                    "post-trade LD",
                )
            )
    else:
        out.append(_check("LIQUIDITY_DAYS", "REJECT", None, None, "DATA_MISSING"))
    return out


def apply_live_portfolio_gate(
    result: PretradeResult,
    *,
    conn: Connection,
    symbol: str,
    side: Literal["BUY", "SELL"],
    mid: Decimal,
    fees: Any,
    session_date: date,
    as_of: datetime,
    engine_config_hash: str,
    portfolio_id: int,
    init_path: Path,
) -> PretradeResult:
    """Replace portfolio checks with live ledger; keep impact/liquidity from pretrade."""
    opposite = repos.has_opposite_working(conn, symbol=symbol, side=side)
    provider = load_provider_for_session(
        conn,
        session_date=session_date,
        config_hash=engine_config_hash or "",
        init_path=init_path,
        portfolio_id=portfolio_id,
        as_of=as_of,
    )
    view = provider.get()
    live = portfolio_checks_live(
        side=side,
        symbol=symbol,
        Q=result.Q,
        mid=mid,
        impact_hi_bps=float(result.impact_bps[1]),
        fees=fees,
        portfolio=view,
        opposite_working=opposite,
    )
    from undercurrent.execution.pretrade import default_paths

    limits = load_limits(default_paths()[0])
    hold_syms = [h.symbol for h in (view.holdings if view else ())]
    marks = load_holding_marks(
        conn, symbols=[*hold_syms, symbol], as_of=as_of, session_date=session_date
    )
    adv: Decimal | None = None
    part = next((c for c in result.checks if c.name == "PARTICIPATION_ADV"), None)
    if part is not None and part.measured and float(part.measured) > 0:
        # measured = Q·P_ref / ADV20 → ADV20 = Q·mid / measured (P_ref≈mid at submit)
        adv = (Decimal(result.Q) * mid) / Decimal(str(part.measured))
    live.extend(
        concentration_checks_live(
            side=side,
            symbol=symbol,
            Q=result.Q,
            mid=mid,
            impact_hi_bps=float(result.impact_bps[1]),
            fees=fees,
            portfolio=view,
            marks=marks,
            limits=limits,
            adv20_vnd=adv,
        )
    )
    kept = [c for c in result.checks if c.name not in _PORTFOLIO_NAMES]
    merged = live + kept
    # Portfolio first (as F006), then impact/other. Never demote pretrade overall
    # when live portfolio checks are cleaner than the impact/liquidity gate.
    overall = cast(Severity, _worst(merged))
    orig = str(result.overall or "PASS")
    if _SEV_RANK.get(orig, 0) > _SEV_RANK.get(overall, 0):
        overall = cast(Severity, orig)
    if any(c.severity == "REJECT" and c.name in _PORTFOLIO_NAMES for c in live):
        if _SEV_RANK[overall] < _SEV_RANK["REJECT"]:
            overall = "REJECT"
    return replace(result, checks=merged, overall=overall)
