"""GET /v1/orders/{id}/lifecycle — read-only trade lifecycle strip (B1).

Assembles existing pretrade / sim_order / sim_fill / TCA / position / post-trade
risk rows filtered by the fixed engine config_hash. Missing steps are
status=missing with no fabricated values. For CANCELLED/REJECTED orders with
no fills, downstream steps are status=na ("không áp dụng").
"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.engine import Connection

from undercurrent.api.deps import db_conn
from undercurrent.api.envelope import wrap
from undercurrent.execution.integrity import active_engine_config_hash
from undercurrent.store import queries as q

router = APIRouter(tags=["orders-lifecycle"])
_HCM = ZoneInfo("Asia/Ho_Chi_Minh")

_STEP_IDS = ("pretrade", "order", "fill", "tca", "position", "risk")
_STEP_MODULE = {
    "pretrade": "pretrade",
    "order": "blotter",
    "fill": "blotter",
    "tca": "blotter",
    "position": "portfolio",
    "risk": "riskOverview",
}
_LABEL_VI = {
    "pretrade": "Trước giao dịch",
    "order": "Lệnh",
    "fill": "Khớp",
    "tca": "Chi phí TH",
    "position": "Vị thế",
    "risk": "Rủi ro",
}
_LABEL_EN = {
    "pretrade": "Pre-trade",
    "order": "Order",
    "fill": "Fill",
    "tca": "TCA",
    "position": "Position",
    "risk": "Risk",
}


def _parse_json(val: Any) -> dict[str, Any]:
    if isinstance(val, dict):
        return val
    if isinstance(val, str):
        import json

        try:
            out = json.loads(val)
            return out if isinstance(out, dict) else {}
        except json.JSONDecodeError:
            return {}
    return {}


def _missing(step_id: str) -> dict[str, Any]:
    return {
        "id": step_id,
        "status": "missing",
        "empty": True,
        "label_vi": f"{_LABEL_VI[step_id]} — chưa có",
        "label_en": f"{_LABEL_EN[step_id]} — none yet",
        "module": _STEP_MODULE[step_id],
        "summary": None,
    }


_NA_VI = {
    "CANCELLED": "Không áp dụng (lệnh đã hủy)",
    "REJECTED": "Không áp dụng (lệnh bị từ chối)",
}
_NA_EN = {
    "CANCELLED": "Not applicable (order cancelled)",
    "REJECTED": "Not applicable (order rejected)",
}


def _na(step_id: str, order_status: str) -> dict[str, Any]:
    return {
        "id": step_id,
        "status": "na",
        "empty": True,
        "label_vi": f"{_LABEL_VI[step_id]} — {_NA_VI[order_status]}",
        "label_en": f"{_LABEL_EN[step_id]} — {_NA_EN[order_status]}",
        "module": _STEP_MODULE[step_id],
        "summary": None,
    }


def _ok(step_id: str, summary: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": step_id,
        "status": "ok",
        "empty": False,
        "label_vi": _LABEL_VI[step_id],
        "label_en": _LABEL_EN[step_id],
        "module": _STEP_MODULE[step_id],
        "summary": summary,
    }


def _session_date_of(order: dict[str, Any]) -> date | None:
    ts = order.get("decision_ts") or order.get("arrival_ts")
    if ts is None:
        return None
    if hasattr(ts, "astimezone"):
        local = ts.astimezone(_HCM)
        d = local.date()
        return d if isinstance(d, date) else None
    return None


@router.get("/orders/{order_id}/lifecycle")
def get_order_lifecycle(
    order_id: int,
    conn: Annotated[Connection, Depends(db_conn)],
) -> dict[str, Any]:
    row = q.get_sim_order(conn, order_id=order_id)
    if not row:
        raise HTTPException(status_code=404, detail="Unknown order_id")

    chash = active_engine_config_hash()
    pretrade = _parse_json(row.get("pretrade"))
    tca = _parse_json(row.get("tca"))
    fills, _ = q.list_sim_fills(conn, order_id=order_id, limit=5000, config_hash=chash)
    filled_qty = sum(int(f.get("qty") or 0) for f in fills)
    session_d = _session_date_of(row)
    symbol = str(row.get("symbol") or "")
    order_status = str(row.get("status") or "").upper()
    not_applicable = order_status in _NA_VI and filled_qty == 0

    steps: list[dict[str, Any]] = []

    # 1 Pre-trade
    has_pre = bool(
        pretrade.get("result_hash")
        or pretrade.get("impact_bps")
        or pretrade.get("checks")
    )
    if pretrade and has_pre:
        pre_checks = pretrade.get("checks")
        steps.append(
            _ok(
                "pretrade",
                {
                    "result_hash": pretrade.get("result_hash"),
                    "config_hash": pretrade.get("config_hash"),
                    "impact_bps": pretrade.get("impact_bps"),
                    "overall": pretrade.get("overall") or row.get("gate_overall"),
                    "checks_count": (
                        len(pre_checks) if isinstance(pre_checks, list) else None
                    ),
                },
            )
        )
    else:
        steps.append(_missing("pretrade"))

    # 2 Order
    steps.append(
        _ok(
            "order",
            {
                "order_id": order_id,
                "symbol": symbol,
                "side": row.get("side"),
                "qty": row.get("qty"),
                "status": row.get("status"),
                "gate_overall": row.get("gate_overall"),
                "decision_ts": row.get("decision_ts"),
            },
        )
    )

    if not_applicable:
        steps.extend(_na(sid, order_status) for sid in ("fill", "tca", "position", "risk"))
        return _respond(row, order_id, symbol, session_d, chash, steps)

    # 3 Fill (scoped to fixed config_hash)
    if fills:
        steps.append(
            _ok(
                "fill",
                {
                    "fills_count": len(fills),
                    "filled_qty": filled_qty,
                    "config_hash": chash,
                    "first_ts": fills[0].get("ts"),
                    "last_ts": fills[-1].get("ts"),
                },
            )
        )
    else:
        steps.append(_missing("fill"))

    # 4 TCA
    tca_hash = tca.get("tca_hash") if tca else None
    if tca and (tca_hash or tca.get("IS_bps") is not None or tca.get("is_bps") is not None):
        steps.append(
            _ok(
                "tca",
                {
                    "tca_hash": tca_hash,
                    "IS_bps": (
                        tca.get("IS_bps")
                        if tca.get("IS_bps") is not None
                        else tca.get("is_bps")
                    ),
                    "Fee_bps": (
                        tca.get("Fee_bps")
                        if tca.get("Fee_bps") is not None
                        else tca.get("fee_bps")
                    ),
                    "filled_qty": tca.get("filled_qty"),
                    "status": tca.get("status"),
                },
            )
        )
    else:
        steps.append(_missing("tca"))

    # 5 Position change caused by this order's own fills — never the account's
    # pre-existing holding.
    if filled_qty > 0:
        sign = -1 if str(row.get("side") or "").upper() == "SELL" else 1
        steps.append(
            _ok(
                "position",
                {
                    "symbol": symbol,
                    "side": row.get("side"),
                    "delta_qty": sign * filled_qty,
                    "session_date": session_d.isoformat() if session_d else None,
                },
            )
        )
    else:
        steps.append(_missing("position"))

    # 6 Risk — post-trade checks already stored on the pretrade snapshot
    raw_checks = pretrade.get("checks")
    risk_checks: list[Any] = list(raw_checks) if isinstance(raw_checks, list) else []
    post = [
        c
        for c in risk_checks
        if isinstance(c, dict)
        and str(c.get("name") or c.get("check") or "").upper().startswith("POST_TRADE")
    ]
    if post:
        steps.append(
            _ok(
                "risk",
                {
                    "checks": [
                        {
                            "name": c.get("name") or c.get("check"),
                            "severity": c.get("severity") or c.get("sev"),
                            "measured": (
                                c.get("measured")
                                if c.get("measured") is not None
                                else c.get("value")
                            ),
                            "threshold": c.get("threshold"),
                        }
                        for c in post
                    ],
                    "gate_overall": row.get("gate_overall"),
                },
            )
        )
    else:
        steps.append(_missing("risk"))

    return _respond(row, order_id, symbol, session_d, chash, steps)


def _respond(
    row: dict[str, Any],
    order_id: int,
    symbol: str,
    session_d: date | None,
    chash: str,
    steps: list[dict[str, Any]],
) -> dict[str, Any]:
    from undercurrent.api.json_fmt import normalize_tree

    assert [s["id"] for s in steps] == list(_STEP_IDS)

    payload = {
        "order_id": order_id,
        "symbol": symbol,
        "session_date": session_d.isoformat() if session_d else None,
        "config_hash": chash,
        "steps": steps,
    }
    return wrap(
        normalize_tree(payload),
        data_as_of=row.get("decision_ts"),
        mode="REPLAY",
        source="NEO",
        quality="OK",
        engine_config_hash=chash,
    )
