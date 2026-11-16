"""FORMULAS §0.6 — time-of-day baselines + SSI daily ADV/σ_d."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import cast

from sqlalchemy import text
from sqlalchemy.engine import Connection

from undercurrent.analytics.stats import robust_z

WARMUP_BASELINE = "WARMUP_BASELINE"


@dataclass(frozen=True, slots=True)
class BaselineResult:
    values: list[float]
    flags: list[str]
    robust_z: float | None = None


_ALLOWED_METRIC_COLS = frozenset(
    {
        "vol",
        "val",
        "f_buy_val",
        "f_sell_val",
        "ofi",
        "obi_twa",
        "wobi_twa",
        "spread_ticks_twa",
    }
)


def collect_slot_samples(
    conn: Connection,
    *,
    symbol: str,
    session_date: date,
    slot: int,
    bar_sec: int,
    metric_col: str,
    n_sessions: int,
    slot_halfwidth: int,
    min_sessions: int,
) -> BaselineResult:
    """Prior-session samples ±w slots; exclude NO_DATA/FEED_GAP/PARTIAL."""
    if metric_col not in _ALLOWED_METRIC_COLS:
        msg = f"unsupported metric_col={metric_col!r}"
        raise ValueError(msg)
    rows = conn.execute(
        text(
            f"""
            SELECT b.{metric_col} AS v, b.session_date
            FROM analytics.bar b
            WHERE b.symbol = :symbol
              AND b.bar_sec = :bar_sec
              AND b.session_date < :d
              AND b.slot BETWEEN :slo AND :shi
              AND NOT (b.quality_flags @> ARRAY['NO_DATA']::text[])
              AND NOT (b.quality_flags @> ARRAY['FEED_GAP']::text[])
              AND NOT (b.quality_flags @> ARRAY['PARTIAL']::text[])
              AND b.{metric_col} IS NOT NULL
            ORDER BY b.session_date DESC
            """
        ),
        {
            "symbol": symbol,
            "bar_sec": bar_sec,
            "d": session_date,
            "slo": slot - slot_halfwidth,
            "shi": slot + slot_halfwidth,
        },
    ).fetchall()
    # limit to N prior sessions
    by_day: dict[date, list[float]] = {}
    for v, sd in rows:
        by_day.setdefault(sd, []).append(float(v))
    days = sorted(by_day.keys(), reverse=True)[:n_sessions]
    flags: list[str] = []
    if len(days) < min_sessions:
        flags.append(WARMUP_BASELINE)
        # pooled all-slot warm-up
        pooled = conn.execute(
            text(
                f"""
                SELECT b.{metric_col} AS v
                FROM analytics.bar b
                WHERE b.symbol = :symbol AND b.bar_sec = :bar_sec
                  AND b.session_date < :d
                  AND NOT (b.quality_flags @> ARRAY['NO_DATA']::text[])
                  AND NOT (b.quality_flags @> ARRAY['FEED_GAP']::text[])
                  AND NOT (b.quality_flags @> ARRAY['PARTIAL']::text[])
                  AND b.{metric_col} IS NOT NULL
                """
            ),
            {"symbol": symbol, "bar_sec": bar_sec, "d": session_date},
        ).fetchall()
        values = [float(r[0]) for r in pooled]
    else:
        values = [v for d0 in days for v in by_day[d0]]
    return BaselineResult(values=values, flags=flags)


def robust_z_with_baseline(
    x: float,
    sample: Sequence[float],
    *,
    n_min: int,
    mad_scale: float,
    iqr_scale: float,
    eps: float = 1e-12,
) -> tuple[float | None, list[str]]:
    rz, flag = robust_z(
        x, sample, n_min=n_min, mad_scale=mad_scale, iqr_scale=iqr_scale, eps=eps
    )
    flags = [flag] if flag else []
    return rz, flags


def adv20_vnd(conn: Connection, *, symbol: str, asof: date) -> float | None:
    row = conn.execute(
        text(
            """
            SELECT AVG(value_vnd) FROM (
              SELECT value_vnd FROM ref.daily_bar
              WHERE symbol = :s AND session_date < :d AND value_vnd IS NOT NULL
              ORDER BY session_date DESC LIMIT 20
            ) t
            """
        ),
        {"s": symbol, "d": asof},
    ).first()
    if row is None or row[0] is None:
        return None
    return float(cast(float | int | str, row[0]))


def sigma_d(conn: Connection, *, symbol: str, asof: date) -> float | None:
    """σ_d from prior daily close log-returns (simple stdev)."""
    rows = conn.execute(
        text(
            """
            SELECT close_px FROM ref.daily_bar
            WHERE symbol = :s AND session_date < :d AND close_px IS NOT NULL
            ORDER BY session_date DESC LIMIT 21
            """
        ),
        {"s": symbol, "d": asof},
    ).fetchall()
    px = [float(r[0]) for r in rows][::-1]
    if len(px) < 2:
        return None
    import math

    rets = [math.log(px[i] / px[i - 1]) for i in range(1, len(px)) if px[i - 1] > 0]
    if len(rets) < 2:
        return None
    mean = sum(rets) / len(rets)
    var = sum((r - mean) ** 2 for r in rets) / (len(rets) - 1)
    return float(var**0.5)
