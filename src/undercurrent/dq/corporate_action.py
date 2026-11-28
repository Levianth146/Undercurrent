"""CORPORATE_ACTION_REBASE — SSI rewrote price history by one constant factor.

SSI adjusts ``close_price`` after a corporate action but leaves volume, value and
``price_change_percent`` unchanged. Stored rows keep the old basis until the whole
history is fetched again, which would put a false return into σ_d (FORMULAS §C
requires adjusted closes). Pure functions; thresholds from ``configs/dq.yaml``
(not part of the engine config_hash). All factors are ratios, prices in VND.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import yaml

from undercurrent.dq.types import Issue

ISSUE_TYPE = "CORPORATE_ACTION_REBASE"
ISSUE_SOURCE = "ssi_daily"
_CONFIG = Path(__file__).resolve().parents[3] / "configs" / "dq.yaml"


@dataclass(frozen=True, slots=True)
class RebaseThresholds:
    min_factor_dev: float  # |new/old − 1| above this is a rewrite candidate
    max_factor_spread: float  # factors of one adjustment agree within this
    min_rows: int  # fewer rows with one factor = ordinary correction
    ref_gap_min: float  # reference-price / official-return gap floor
    ref_gap_ticks: float  # … or this many ticks, whichever is larger


def load_thresholds(path: Path = _CONFIG) -> RebaseThresholds:
    """``corporate_action`` block of configs/dq.yaml."""
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))["corporate_action"]
    return RebaseThresholds(
        min_factor_dev=float(raw["min_factor_dev"]),
        max_factor_spread=float(raw["max_factor_spread"]),
        min_rows=int(raw["min_rows"]),
        ref_gap_min=float(raw["ref_gap_min"]),
        ref_gap_ticks=float(raw["ref_gap_ticks"]),
    )


@dataclass(frozen=True, slots=True)
class CloseChange:
    """One stored row whose close a newer fetch rewrote (VND, shares)."""

    symbol: str
    session_date: date
    old_close: Decimal
    new_close: Decimal
    old_volume: int | None
    new_volume: int | None
    old_value: Decimal | None
    new_value: Decimal | None


@dataclass(frozen=True, slots=True)
class Rebase:
    symbol: str
    factor: float  # new close / old close
    dates: tuple[date, ...]


def detect_rebases(changes: Sequence[CloseChange], thresholds: RebaseThresholds) -> list[Rebase]:
    """Rows rewritten by one constant factor with volume and value unchanged.

    At most one result per symbol and factor cluster, ordered by (symbol, first date).
    """
    by_symbol: dict[str, list[tuple[float, date]]] = {}
    for c in changes:
        if c.old_close <= 0 or c.old_volume != c.new_volume or c.old_value != c.new_value:
            continue
        factor = float(c.new_close / c.old_close)
        if abs(factor - 1.0) > thresholds.min_factor_dev:
            by_symbol.setdefault(c.symbol, []).append((factor, c.session_date))

    out: list[Rebase] = []
    for symbol in sorted(by_symbol):
        clusters: list[list[tuple[float, date]]] = []
        for item in sorted(by_symbol[symbol]):
            if clusters and item[0] - clusters[-1][0][0] <= thresholds.max_factor_spread:
                clusters[-1].append(item)
            else:
                clusters.append([item])
        found = [
            Rebase(
                symbol=symbol,
                factor=sorted(f for f, _ in cluster)[len(cluster) // 2],
                dates=tuple(sorted({d for _, d in cluster})),
            )
            for cluster in clusters
            if len({d for _, d in cluster}) >= thresholds.min_rows
        ]
        out.extend(sorted(found, key=lambda r: r.dates[0]))
    return out


def gap_limit(close: Decimal, tick: Decimal, thresholds: RebaseThresholds) -> float:
    """Largest relative gap still explained by provider tick noise."""
    return max(thresholds.ref_gap_min, thresholds.ref_gap_ticks * float(tick / close))


def reference_gap(
    *,
    prev_close: Decimal,
    close: Decimal,
    price_change: Decimal,
    tick: Decimal,
    thresholds: RebaseThresholds,
) -> float | None:
    """reference / previous close when they disagree beyond tick noise, else None.

    reference = close − price_change. Not valid on UPCoM (reference is an average
    price). Actions smaller than the limit are not seen by this check.
    """
    if prev_close <= 0 or close <= 0:
        return None
    factor = float((close - price_change) / prev_close)
    return factor if abs(factor - 1.0) > gap_limit(prev_close, tick, thresholds) else None


@dataclass(frozen=True, slots=True)
class PricePoint:
    session_date: date
    close: Decimal
    change_pct: float | None  # provider official % change vs reference price
    exchange: str


def basis_breaks(
    series: Sequence[PricePoint],
    *,
    tick_for: Callable[[str, Decimal], Decimal],
    thresholds: RebaseThresholds,
) -> list[tuple[date, date, float]]:
    """(previous date, date, factor) where two closes do not reproduce the official return.

    factor = (close_t / close_t−1) / (1 + change_pct/100). ``series`` is ascending by
    date; pairs touching UPCoM or lacking ``change_pct`` are skipped.
    """
    out: list[tuple[date, date, float]] = []
    for prev, cur in zip(series, series[1:], strict=False):
        if cur.change_pct is None or "UPCOM" in (prev.exchange, cur.exchange):
            continue
        official = 1.0 + cur.change_pct / 100.0
        if prev.close <= 0 or cur.close <= 0 or official <= 0:
            continue
        factor = float(cur.close / prev.close) / official
        if abs(factor - 1.0) > gap_limit(cur.close, tick_for(cur.exchange, cur.close), thresholds):
            out.append((prev.session_date, cur.session_date, factor))
    return out


def corporate_action_issues(
    *,
    session_date: date,
    markers: Sequence[Mapping[str, Any]],
    observed: Sequence[Rebase],
    refused: Mapping[str, Mapping[str, Any]] | None = None,
) -> list[Issue]:
    """One WARN per symbol from bronze rebase markers and rewrites seen by ingest.

    ``markers`` are this day's; ``refused`` maps a symbol whose rows ingest refused to
    its open ``begin`` marker (which may be from an earlier day).

    status: ``applied`` (full history committed), ``held`` (incomplete, nothing of
    it stored) or ``observed`` (rewritten rows without a marker). A forced refetch
    that committed and rewrote nothing raises no issue.
    """
    seen: dict[str, dict[str, Any]] = {}
    for r in observed:  # ordered by first date: the latest cluster wins
        seen[r.symbol] = {
            "factor": round(r.factor, 6),
            "first_date": r.dates[0].isoformat(),
            "last_date": r.dates[-1].isoformat(),
            "n_rows": len(r.dates),
        }
    committed = {(m["conn_id"], m["symbol"]) for m in markers if m["phase"] == "commit"}
    details: dict[str, dict[str, Any]] = {}
    for m in markers:  # write order: the latest attempt wins
        if m["phase"] != "begin":
            continue
        symbol = str(m["symbol"])
        applied = (m["conn_id"], symbol) in committed
        if applied and m.get("reason") == "forced" and symbol not in seen:
            continue
        details[symbol] = {
            **{k: m.get(k) for k in ("reason", "factor", "first_date", "last_date", "n_rows")},
            **(seen.get(symbol, {}) if applied else {}),
            "status": "applied" if applied else "held",
        }
    for symbol, opened in (refused or {}).items():
        details.setdefault(
            symbol,
            {
                **{k: opened.get(k) for k in ("reason", "factor", "first_date", "last_date",
                                               "n_rows")},
                "status": "held",
            },
        )
    for symbol, found in seen.items():
        details.setdefault(symbol, {**found, "status": "observed"})
    return [
        Issue(
            issue_type=ISSUE_TYPE,
            severity="WARN",
            session_date=session_date,
            symbol=symbol,
            provider="SSI",
            details=details[symbol],
            source=ISSUE_SOURCE,
        )
        for symbol in sorted(details)
    ]
