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
    """Mean of exactly 20 finished sessions with session_date < asof; else None."""
    rows = conn.execute(
        text(
            """
            SELECT value_vnd FROM ref.daily_bar
            WHERE symbol = :s AND session_date < :d AND value_vnd IS NOT NULL
            ORDER BY session_date DESC LIMIT 20
            """
        ),
        {"s": symbol, "d": asof},
    ).fetchall()
    if len(rows) < 20:
        return None
    vals = [float(cast(float | int | str, r[0])) for r in rows]
    return sum(vals) / 20.0


def sigma_d(
    conn: Connection,
    *,
    symbol: str,
    asof: date,
    n_sessions: int = 60,
    n_min: int = 20,
    mad_scale: float = 1.4826,
) -> float | None:
    """FORMULAS §C — robust σ_d of daily log returns; n_min=20 else None."""
    import math

    from undercurrent.analytics.stats import mad

    rows = conn.execute(
        text(
            """
            SELECT close_px FROM ref.daily_bar
            WHERE symbol = :s AND session_date < :d AND close_px IS NOT NULL
            ORDER BY session_date DESC LIMIT :lim
            """
        ),
        {"s": symbol, "d": asof, "lim": n_sessions + 1},
    ).fetchall()
    px = [float(r[0]) for r in rows][::-1]
    if len(px) < 2:
        return None
    rets = [math.log(px[i] / px[i - 1]) for i in range(1, len(px)) if px[i - 1] > 0]
    if len(rets) < n_min:
        return None
    sd = mad_scale * mad(rets)
    return float(sd) if sd > 0.0 else None


def count_prior_bar_sessions(
    conn: Connection,
    *,
    symbol: str,
    session_date: date,
    bar_sec: int = 60,
) -> int:
    """Distinct prior sessions with usable 1m bars (for EV ≥5 gate)."""
    row = conn.execute(
        text(
            """
            SELECT COUNT(DISTINCT session_date) FROM analytics.bar
            WHERE symbol = :s AND bar_sec = :b AND session_date < :d
              AND NOT (quality_flags @> ARRAY['NO_DATA']::text[])
            """
        ),
        {"s": symbol, "b": bar_sec, "d": session_date},
    ).first()
    return int(row[0]) if row and row[0] is not None else 0
