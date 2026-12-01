"""Market strip — index last/change, breadth, VN30F1M basis, 1-day sparkline.

FORMULAS §D2: basis_pts = F − VN30. Front-month = most liquid futures code
present that session (KRX opaque codes; never parse month from code). When
ref.instrument.meta carries lastTradingDate, prefer smallest LTD ≥ session_date.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date, datetime
from typing import Annotated, Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.engine import Connection

from undercurrent.api.deps import db_conn
from undercurrent.api.envelope import wrap
from undercurrent.api.json_fmt import normalize_tree
from undercurrent.api.params import Slot

router = APIRouter(tags=["market"])
HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def _spark(
    conn: Connection, *, session_date: date, symbol: str, at: datetime | None
) -> list[float]:
    """Downsample index values across the session to ≤48 points."""
    params: dict[str, Any] = {"d": session_date, "s": symbol}
    extra = ""
    if at is not None:
        params["at"] = at
        extra = "AND exchange_ts <= CAST(:at AS timestamptz)"
    rows = conn.execute(
        text(
            f"""
            SELECT exchange_ts, index_value
            FROM mkt.index_snapshot
            WHERE session_date = :d AND symbol = :s
              {extra}
            ORDER BY exchange_ts
            """
        ),
        params,
    ).mappings().all()
    vals = [float(r["index_value"]) for r in rows if r["index_value"] is not None]
    if len(vals) <= 48:
        return vals
    step = max(1, len(vals) // 48)
    return vals[::step][:48]


def _asof_row(
    conn: Connection, *, session_date: date, symbol: str, at: datetime | None
) -> dict[str, Any] | None:
    params: dict[str, Any] = {"d": session_date, "s": symbol}
    extra = ""
    if at is not None:
        params["at"] = at
        extra = "AND exchange_ts <= CAST(:at AS timestamptz)"
    row = conn.execute(
        text(
            f"""
            SELECT exchange_ts, index_value, change_pct, advances, declines, unchanged
            FROM mkt.index_snapshot
            WHERE session_date = :d AND symbol = :s
              {extra}
            ORDER BY exchange_ts DESC
            LIMIT 1
            """
        ),
        params,
    ).mappings().first()
    return dict(row) if row else None


def _parse_ltd(raw: Any) -> date | None:
    if raw is None:
        return None
    s = str(raw).strip()
    candidates = [s[:10], s]
    for cand in candidates:
        for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
            try:
                return datetime.strptime(cand, fmt).date()  # noqa: DTZ007
            except ValueError:
                continue
    return None


def _front_month_symbol(conn: Connection, *, session_date: date) -> str | None:
    """Front-month VN30 futures: smallest lastTradingDate ≥ session_date, else most frames."""
    meta_rows = conn.execute(
        text(
            """
            SELECT symbol, meta
            FROM ref.instrument
            WHERE instrument_type = 'FUTURE' AND in_universe IS TRUE
            """
        )
    ).mappings().all()
    dated: list[tuple[date, str]] = []
    for r in meta_rows:
        raw_meta = r.get("meta")
        meta: dict[str, Any] = raw_meta if isinstance(raw_meta, dict) else {}
        ltd = _parse_ltd(
            meta.get("lastTradingDate")
            or meta.get("last_trading_date")
            or meta.get("expiry_date")
        )
        if ltd is not None and ltd >= session_date:
            dated.append((ltd, str(r["symbol"])))
    if dated:
        dated.sort(key=lambda x: (x[0], x[1]))
        return dated[0][1]
    # Fallback: most liquid contract that day (opaque KRX codes)
    row = conn.execute(
        text(
            """
            SELECT symbol, COUNT(*)::bigint AS n
            FROM deriv.future_snapshot
            WHERE session_date = :d AND last_px IS NOT NULL
            GROUP BY symbol
            ORDER BY n DESC, symbol ASC
            LIMIT 1
            """
        ),
        {"d": session_date},
    ).mappings().first()
    return str(row["symbol"]) if row else None


def _fut_asof(
    conn: Connection, *, session_date: date, symbol: str, at: datetime | None
) -> dict[str, Any] | None:
    params: dict[str, Any] = {"d": session_date, "s": symbol}
    extra = ""
    if at is not None:
        params["at"] = at
        extra = "AND exchange_ts <= CAST(:at AS timestamptz)"
    row = conn.execute(
        text(
            f"""
            SELECT exchange_ts, last_px, bid_px_1, ask_px_1
            FROM deriv.future_snapshot
            WHERE session_date = :d AND symbol = :s
              {extra}
              AND (last_px IS NOT NULL OR (bid_px_1 IS NOT NULL AND ask_px_1 IS NOT NULL))
            ORDER BY exchange_ts DESC
            LIMIT 1
            """
        ),
        params,
    ).mappings().first()
    return dict(row) if row else None


def _fut_px(row: Mapping[str, Any] | dict[str, Any] | None) -> float | None:
    if not row:
        return None
    if row.get("last_px") is not None:
        try:
            return float(row["last_px"])
        except (TypeError, ValueError):
            pass
    try:
        b, a = row.get("bid_px_1"), row.get("ask_px_1")
        if b is not None and a is not None:
            return (float(b) + float(a)) / 2.0
    except (TypeError, ValueError):
        pass
    return None


def _fut_spark(
    conn: Connection, *, session_date: date, symbol: str, at: datetime | None
) -> list[float]:
    """Downsample futures last prices across the session to ≤48 points.

    Sampled in SQL: a session has up to about a million frames.
    """
    params: dict[str, Any] = {"d": session_date, "s": symbol}
    extra = ""
    if at is not None:
        params["at"] = at
        extra = "AND exchange_ts <= CAST(:at AS timestamptz)"
    where = f"""
        FROM deriv.future_snapshot
        WHERE session_date = :d AND symbol = :s AND last_px IS NOT NULL
          {extra}
    """
    rows = conn.execute(
        text(
            f"""
            SELECT last_px
            FROM (
              SELECT last_px, ROW_NUMBER() OVER (ORDER BY exchange_ts) - 1 AS i
              {where}
            ) t
            WHERE i % (SELECT GREATEST(1, COUNT(*) / 48) {where}) = 0
            ORDER BY i
            LIMIT 48
            """
        ),
        params,
    ).mappings().all()
    return [float(r["last_px"]) for r in rows]


def _fut_session_open(
    conn: Connection, *, session_date: date, symbol: str
) -> float | None:
    row = conn.execute(
        text(
            """
            SELECT last_px
            FROM deriv.future_snapshot
            WHERE session_date = :d AND symbol = :s AND last_px IS NOT NULL
            ORDER BY exchange_ts ASC
            LIMIT 1
            """
        ),
        {"d": session_date, "s": symbol},
    ).mappings().first()
    if not row or row.get("last_px") is None:
        return None
    try:
        return float(row["last_px"])
    except (TypeError, ValueError):
        return None


@router.get("/market/{session_date}")
def market_strip(
    session_date: date,
    conn: Annotated[Connection, Depends(db_conn)],
    at: Annotated[Slot | None, Query(description="HH:MM Asia/Ho_Chi_Minh")] = None,
) -> dict[str, Any]:
    at_ts: datetime | None = None
    if at:
        hh, mm = at.split(":")
        at_ts = datetime(
            session_date.year,
            session_date.month,
            session_date.day,
            int(hh),
            int(mm),
            tzinfo=HCM,
        )
    chips: list[dict[str, Any]] = []
    last_ts = None
    vn30_last: float | None = None
    for sym in ("VNINDEX", "VN30"):
        row = _asof_row(conn, session_date=session_date, symbol=sym, at=at_ts)
        spark = _spark(conn, session_date=session_date, symbol=sym, at=at_ts)
        if row:
            last_ts = row.get("exchange_ts") or last_ts
            try:
                last_v = float(row["index_value"]) if row.get("index_value") is not None else None
            except (TypeError, ValueError):
                last_v = None
            if sym == "VN30":
                vn30_last = last_v
            chips.append(
                {
                    "symbol": sym,
                    "last": row.get("index_value"),
                    "change_pct": row.get("change_pct"),
                    "spark": spark,
                    "advances": row.get("advances"),
                    "declines": row.get("declines"),
                    "unchanged": row.get("unchanged"),
                }
            )
        else:
            chips.append(
                {
                    "symbol": sym,
                    "last": None,
                    "change_pct": None,
                    "spark": spark,
                    "advances": None,
                    "declines": None,
                    "unchanged": None,
                }
            )

    # VN30F1M basis: front-month futures last − VN30 (FORMULAS §D2)
    front = _front_month_symbol(conn, session_date=session_date)
    if front:
        frow = _fut_asof(conn, session_date=session_date, symbol=front, at=at_ts)
        f_px = _fut_px(frow)
        f_spark = _fut_spark(conn, session_date=session_date, symbol=front, at=at_ts)
        f_open = _fut_session_open(conn, session_date=session_date, symbol=front)
        chg: float | None = None
        if f_px is not None and f_open is not None and f_open != 0:
            chg = 100.0 * (f_px - f_open) / f_open
        basis_pts = (f_px - vn30_last) if f_px is not None and vn30_last is not None else None
        if frow and frow.get("exchange_ts"):
            last_ts = frow["exchange_ts"] or last_ts
        chips.append(
            {
                "symbol": "VN30F1M",
                "contract": front,
                "last": f_px,
                "change_pct": chg,
                "spark": f_spark,
                "basis_pts": basis_pts,
                "note": None if f_px is not None else "NO_DATA",
            }
        )
    else:
        chips.append(
            {
                "symbol": "VN30F1M",
                "contract": None,
                "last": None,
                "change_pct": None,
                "spark": [],
                "basis_pts": None,
                "note": "NO_DATA",
            }
        )

    vn = next((c for c in chips if c["symbol"] == "VNINDEX"), {})
    breadth = {
        "advances": vn.get("advances"),
        "declines": vn.get("declines"),
        "unchanged": vn.get("unchanged"),
    }

    # Session tiles — matched value, foreign net, VN30F OI, phase (fill strip dead space)
    extras_params: dict[str, Any] = {"d": session_date}
    extras_at = ""
    if at_ts is not None:
        extras_params["at"] = at_ts
        extras_at = "AND exchange_ts <= CAST(:at AS timestamptz)"

    matched_row = conn.execute(
        text(
            f"""
            SELECT COALESCE(SUM(cum_val), 0) AS total_matched_vnd
            FROM (
              SELECT DISTINCT ON (symbol) cum_val
              FROM mkt.quote_snapshot
              WHERE session_date = :d
                {extras_at}
                AND symbol ~ '^[A-Z]{{3}}$'
                AND cum_val IS NOT NULL
              ORDER BY symbol, exchange_ts DESC
            ) t
            """
        ),
        extras_params,
    ).mappings().first()
    total_matched = matched_row["total_matched_vnd"] if matched_row else None

    foreign_params: dict[str, Any] = {"d": session_date}
    foreign_at = ""
    if at_ts is not None:
        foreign_params["at"] = at_ts
        foreign_at = "AND bar_end <= CAST(:at AS timestamptz)"
    # One config_hash only — avoid double-counting multi-run sessions
    foreign_row = conn.execute(
        text(
            f"""
            WITH cfg AS (
              SELECT config_hash
              FROM analytics.bar
              WHERE session_date = :d AND bar_sec = 60
              ORDER BY bar_end DESC
              LIMIT 1
            )
            SELECT COALESCE(SUM(COALESCE(f_buy_val, 0) - COALESCE(f_sell_val, 0)), 0)
              AS foreign_net_vnd
            FROM analytics.bar
            WHERE session_date = :d AND bar_sec = 60
              AND config_hash = (SELECT config_hash FROM cfg)
              AND symbol !~ '^41'
              AND symbol NOT IN ('VNINDEX', 'VN30', 'VN30F1M')
              {foreign_at}
            """
        ),
        foreign_params,
    ).mappings().first()
    foreign_net = foreign_row["foreign_net_vnd"] if foreign_row else None

    oi_val: int | None = None
    if front:
        oi_params: dict[str, Any] = {"d": session_date, "s": front}
        oi_extra = ""
        if at_ts is not None:
            oi_params["at"] = at_ts
            oi_extra = "AND exchange_ts <= CAST(:at AS timestamptz)"
        oi_row = conn.execute(
            text(
                f"""
                SELECT open_interest
                FROM deriv.future_snapshot
                WHERE session_date = :d AND symbol = :s AND open_interest IS NOT NULL
                  {oi_extra}
                ORDER BY exchange_ts DESC
                LIMIT 1
                """
            ),
            oi_params,
        ).mappings().first()
        if oi_row and oi_row.get("open_interest") is not None:
            oi_val = int(oi_row["open_interest"])

    # Phase follows the selected slot clock (FORMULAS §0.2), not last quote phase.
    from undercurrent.market_rules import session_phase_at

    if at_ts is not None:
        session_phase = session_phase_at("HOSE", at_ts)
    else:
        phase_row = conn.execute(
            text(
                f"""
                SELECT phase
                FROM mkt.quote_snapshot
                WHERE session_date = :d
                  {extras_at}
                ORDER BY exchange_ts DESC
                LIMIT 1
                """
            ),
            extras_params,
        ).mappings().first()
        session_phase = phase_row["phase"] if phase_row else None

    adv20_row = conn.execute(
        text(
            """
            WITH daily AS (
              SELECT session_date, COALESCE(SUM(value_vnd), 0) AS day_val
              FROM ref.daily_bar
              WHERE session_date < :d
                AND symbol ~ '^[A-Z]{3}$'
                AND value_vnd IS NOT NULL
              GROUP BY session_date
              ORDER BY session_date DESC
              LIMIT 20
            )
            SELECT AVG(day_val) AS adv20_market_vnd, COUNT(*) AS n FROM daily
            """
        ),
        {"d": session_date},
    ).mappings().first()
    liquidity_vs_adv20: float | None = None
    if (
        adv20_row
        and adv20_row.get("n") == 20
        and adv20_row.get("adv20_market_vnd") is not None
        and total_matched is not None
    ):
        adv20_m = float(adv20_row["adv20_market_vnd"])
        if adv20_m > 0:
            liquidity_vs_adv20 = float(total_matched) / adv20_m

    session_tiles = {
        "total_matched_vnd": str(total_matched) if total_matched is not None else None,
        "foreign_net_vnd": str(foreign_net) if foreign_net is not None else None,
        "vn30f_oi": oi_val,
        "session_phase": session_phase,
        "liquidity_vs_adv20": liquidity_vs_adv20,
    }

    quality: str = "OK" if any(c.get("last") is not None for c in chips) else "NO_DATA"
    return wrap(
        normalize_tree(
            {
                "as_of_slot": at,
                "chips": chips,
                "breadth": breadth,
                "session_tiles": session_tiles,
            }
        ),
        data_as_of=last_ts,
        mode="REPLAY",
        source="NEO",
        quality="OK" if quality == "OK" else "NO_DATA",
    )


@router.get("/market/{session_date}/intraday")
def market_intraday(
    session_date: date,
    conn: Annotated[Connection, Depends(db_conn)],
    at: Annotated[Slot | None, Query(description="HH:MM Asia/Ho_Chi_Minh")] = None,
) -> dict[str, Any]:
    """VN30 intraday line + market-wide foreign net (Σ equity bar ΔNFV) on 1m grid."""
    from undercurrent.api.deps import DuplicateRunsError, raise_duplicate_http, resolve_run

    at_ts: datetime | None = None
    if at:
        hh, mm = at.split(":")
        at_ts = datetime(
            session_date.year,
            session_date.month,
            session_date.day,
            int(hh),
            int(mm),
            tzinfo=HCM,
        )
    try:
        resolved = resolve_run(conn, session_date=session_date, engine_config_hash=None)
    except DuplicateRunsError as exc:
        raise_duplicate_http(exc)
        raise

    # VN30 from index_snapshot → 1-minute last
    vn_params: dict[str, Any] = {"d": session_date}
    vn_extra = ""
    if at_ts is not None:
        vn_params["at"] = at_ts
        vn_extra = "AND exchange_ts <= CAST(:at AS timestamptz)"
    vn_rows = conn.execute(
        text(
            f"""
            SELECT date_trunc('minute', exchange_ts) AS t, MAX(index_value) AS v
            FROM mkt.index_snapshot
            WHERE session_date = :d AND symbol = 'VN30'
              {vn_extra}
            GROUP BY 1
            ORDER BY 1
            """
        ),
        vn_params,
    ).mappings().all()
    vn30 = [
        {"ts": r["t"], "value": float(r["v"]) if r["v"] is not None else None}
        for r in vn_rows
    ]

    foreign_net: list[dict[str, Any]] = []
    if resolved.engine_config_hash:
        f_params: dict[str, Any] = {
            "d": session_date,
            "h": resolved.engine_config_hash,
        }
        f_extra = ""
        if at_ts is not None:
            f_params["at"] = at_ts
            f_extra = "AND bar_end <= CAST(:at AS timestamptz)"
        f_rows = conn.execute(
            text(
                f"""
                SELECT bar_end AS t,
                       SUM(COALESCE(f_buy_val, 0) - COALESCE(f_sell_val, 0)) AS net
                FROM analytics.bar
                WHERE session_date = :d AND config_hash = :h AND bar_sec = 60
                  AND symbol !~ '^41'
                  AND symbol NOT IN ('VNINDEX', 'VN30', 'VN30F1M')
                  {f_extra}
                GROUP BY bar_end
                ORDER BY bar_end
                """
            ),
            f_params,
        ).mappings().all()
        foreign_net = [
            {"ts": r["t"], "net": float(r["net"]) if r["net"] is not None else 0.0}
            for r in f_rows
        ]

    last = vn30[-1]["ts"] if vn30 else (foreign_net[-1]["ts"] if foreign_net else None)
    return wrap(
        normalize_tree({"vn30": vn30, "foreign_net": foreign_net}),
        data_as_of=last,
        mode=resolved.mode,
        source="NEO",
        quality=resolved.quality if (vn30 or foreign_net) else "NO_DATA",
        run_id=resolved.run_id,
        engine_config_hash=resolved.engine_config_hash,
        stage_hint=resolved.stage_hint,
        dq_flags=resolved.dq_flags,
    )
