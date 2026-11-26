"""GET /v1/method/examples — worked numbers from DB for the Method page."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.engine import Connection

from undercurrent.api.deps import db_conn
from undercurrent.api.envelope import wrap
from undercurrent.execution.integrity import active_engine_config_hash

_HCM = ZoneInfo("Asia/Ho_Chi_Minh")

router = APIRouter(tags=["method"])


def _foreign_accum_example(conn: Connection, *, config_hash: str) -> dict[str, Any] | None:
    """Strong STEALTH_ACCUMULATION with S+ dominating — never VPB (two-sided risk)."""
    row = conn.execute(
        text(
            """
            SELECT symbol,
                   session_date::text AS session_date,
                   to_char(ts AT TIME ZONE 'Asia/Ho_Chi_Minh', 'HH24:MI') AS hhmm,
                   (explanation->>'s_pos')::float AS s_pos,
                   (explanation->>'s_neg')::float AS s_neg,
                   (explanation->>'z_a')::float AS z_a,
                   COALESCE(
                     (explanation->>'window_dnfv_vnd')::float,
                     (explanation->>'run_dnfv_vnd')::float,
                     (explanation->>'dnfv_vnd')::float
                   ) AS dnfv_vnd,
                   (explanation->>'h')::float AS h,
                   (explanation->>'window_min')::int AS window_min
            FROM analytics.alert
            WHERE module = 'A'
              AND alert_type = 'STEALTH_ACCUMULATION'
              AND symbol <> 'VPB'
              AND config_hash = :h
              AND session_date BETWEEN DATE '2026-11-16' AND DATE '2026-11-23'
              AND (explanation->>'s_pos')::float > 4
              AND (explanation->>'s_pos')::float
                  >= COALESCE((explanation->>'s_neg')::float, 0)
              AND COALESCE(
                    (explanation->>'window_dnfv_vnd')::float,
                    (explanation->>'run_dnfv_vnd')::float
                  ) IS NOT NULL
              -- Reject last-bar masquerading as window (S+ high, Σ tiny)
              AND abs(COALESCE(
                    (explanation->>'window_dnfv_vnd')::float,
                    (explanation->>'run_dnfv_vnd')::float,
                    0
                  )) >= 0.5e9
            ORDER BY (explanation->>'s_pos')::float DESC, ts DESC
            LIMIT 1
            """
        ),
        {"h": config_hash},
    ).mappings().first()
    return dict(row) if row else None


def _book_pull_example(conn: Connection, *, config_hash: str) -> dict[str, Any] | None:
    row = conn.execute(
        text(
            """
            SELECT symbol,
                   session_date::text AS session_date,
                   to_char(ts AT TIME ZONE 'Asia/Ho_Chi_Minh', 'YYYY-MM-DD HH24:MI:SS')
                     AS ts_hcm,
                   side,
                   price::float AS px,
                   qty,
                   (details->>'net_cancel')::bigint AS net_cancel,
                   (details->>'wall_qty_t0')::bigint AS wall_qty_t0
            FROM analytics.book_event
            WHERE kind = 'PULL'
              AND config_hash = :h
              AND session_date BETWEEN DATE '2026-11-16' AND DATE '2026-11-23'
              AND COALESCE((details->>'net_cancel')::bigint, qty) > 100000
            ORDER BY COALESCE((details->>'net_cancel')::bigint, qty) DESC, ts
            LIMIT 1
            """
        ),
        {"h": config_hash},
    ).mappings().first()
    return dict(row) if row else None


def _tca_example(conn: Connection) -> dict[str, Any] | None:
    import json

    row = conn.execute(
        text(
            """
            SELECT order_id, symbol, qty, tca, pretrade
            FROM exec.sim_order
            WHERE order_id = 42
            LIMIT 1
            """
        )
    ).mappings().first()
    if not row:
        return None

    def _obj(raw: Any) -> dict[str, Any]:
        if isinstance(raw, dict):
            return raw
        if isinstance(raw, str):
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                return {}
            return data if isinstance(data, dict) else {}
        return {}

    tca = _obj(row.get("tca"))
    pre = _obj(row.get("pretrade"))
    return {
        "order_id": int(row["order_id"]),
        "symbol": row["symbol"],
        "qty": int(row["qty"] or 0),
        "IS_bps": tca.get("IS_bps") or tca.get("is_bps"),
        "impact_bps": pre.get("impact_bps") or tca.get("forecast_impact_bps"),
    }


@router.get("/method/examples")
def method_examples(
    conn: Annotated[Connection, Depends(db_conn)],
) -> dict[str, Any]:
    """Worked Method-page numbers — always from DB (never hard-coded in markdown)."""
    chash = active_engine_config_hash()
    payload = {
        "foreign_accum": _foreign_accum_example(conn, config_hash=chash),
        "book_pull": _book_pull_example(conn, config_hash=chash),
        "tca_order": _tca_example(conn),
        "config_hash": chash,
    }
    fa = payload["foreign_accum"]
    as_of = (
        str(fa["session_date"])
        if isinstance(fa, dict) and fa.get("session_date")
        else datetime.now(_HCM).date().isoformat()
    )
    return wrap(
        payload,
        data_as_of=as_of,
        mode="REPLAY",
        source="NEO",
        quality="OK" if payload["foreign_accum"] else "DEGRADED",
    )
