"""FastAPI dependencies: DB, run resolution, pretrade hash verify."""

from __future__ import annotations

import json
from collections.abc import Generator
from dataclasses import dataclass
from datetime import date
from typing import Any, Literal

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

from undercurrent.execution.integrity import active_engine_config_hash
from undercurrent.ops.stage_run import get_stage_run
from undercurrent.store.db import make_engine

Quality = Literal["OK", "DEGRADED", "STALE", "NO_DATA"]


class DuplicateRunsError(Exception):
    """More than one run_id for (session_date, engine_config_hash)."""

    def __init__(self, session_date: date, engine_config_hash: str, run_ids: list[str]) -> None:
        self.session_date = session_date
        self.engine_config_hash = engine_config_hash
        self.run_ids = run_ids
        super().__init__(
            f"DUPLICATE_RUNS date={session_date} hash={engine_config_hash[:12]}… "
            f"ids={run_ids}"
        )


@dataclass(frozen=True)
class ResolvedRun:
    session_date: date
    engine_config_hash: str
    run_id: str | None
    quality: Quality
    mode: Literal["LIVE", "REPLAY"]
    stage_status: str | None
    stage_hint: dict[str, Any] | None


def get_engine() -> Engine:
    return make_engine()


def db_conn() -> Generator[Connection, None, None]:
    eng = get_engine()
    with eng.connect() as conn:
        yield conn


def _parse_oh(raw: Any) -> dict[str, Any]:
    if raw is None:
        return {}
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return {}
        return data if isinstance(data, dict) else {}
    return {}


def _distinct_run_ids(conn: Connection, *, session_date: date, engine_hash: str) -> list[str]:
    """Legacy path: bars have no run_id column; use alert ∪ book_event."""
    rows = conn.execute(
        text(
            """
            SELECT DISTINCT run_id FROM (
              SELECT run_id FROM analytics.alert
               WHERE session_date = :d AND config_hash = :h
              UNION
              SELECT run_id FROM analytics.book_event
               WHERE session_date = :d AND config_hash = :h
            ) u
            WHERE run_id IS NOT NULL AND run_id <> ''
            ORDER BY run_id
            """
        ),
        {"d": session_date, "h": engine_hash},
    ).fetchall()
    return [str(r[0]) for r in rows]


def _has_bars(conn: Connection, *, session_date: date, engine_hash: str) -> bool:
    n = conn.execute(
        text(
            "SELECT 1 FROM analytics.bar WHERE session_date = :d AND config_hash = :h LIMIT 1"
        ),
        {"d": session_date, "h": engine_hash},
    ).first()
    return n is not None


def resolve_run(
    conn: Connection,
    *,
    session_date: date,
    engine_config_hash: str | None = None,
) -> ResolvedRun:
    """Resolve the single run for (date, engine_config_hash). Raises DuplicateRunsError."""
    h = engine_config_hash or active_engine_config_hash()
    stage = get_stage_run(conn, session_date=session_date, stage="engine")
    stage_status = str(stage["status"]) if stage else None
    oh = _parse_oh(stage.get("output_hashes") if stage else None)

    run_id: str | None = None
    oh_run = oh.get("run_id")
    oh_hash = oh.get("config_hash")
    if oh_run and (oh_hash is None or str(oh_hash) == h):
        run_id = str(oh_run)
    else:
        ids = _distinct_run_ids(conn, session_date=session_date, engine_hash=h)
        if len(ids) > 1:
            raise DuplicateRunsError(session_date, h, ids)
        if len(ids) == 1:
            run_id = ids[0]
        elif not _has_bars(conn, session_date=session_date, engine_hash=h):
            run_id = None
        else:
            # Bars exist for hash but no run_id stamped on alert/book — treat as NO_DATA
            # for lineage unless stage_run later gains run_id.
            run_id = None

    engine_ok = stage_status == "ok"
    if run_id is None:
        quality: Quality = "NO_DATA"
        hint = None
    elif engine_ok:
        quality = "OK"
        hint = None
    else:
        quality = "STALE"
        hint = {
            "engine_status": stage_status or "missing",
            "message": "Serving single run while engine stage is not ok",
        }

    mode: Literal["LIVE", "REPLAY"] = "REPLAY"
    if run_id and run_id.startswith("LIVE"):
        mode = "LIVE"

    return ResolvedRun(
        session_date=session_date,
        engine_config_hash=h,
        run_id=run_id,
        quality=quality,
        mode=mode,
        stage_status=stage_status,
        stage_hint=hint,
    )


def raise_duplicate_http(exc: DuplicateRunsError) -> None:
    raise HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail={
            "error": "DUPLICATE_RUNS",
            "session_date": exc.session_date.isoformat(),
            "engine_config_hash": exc.engine_config_hash,
            "run_ids": exc.run_ids,
        },
    )


def load_pretrade_snapshot(conn: Connection, *, result_hash: str) -> dict[str, Any] | None:
    """Load PRETRADE audit after_state by entity_id / result_hash prefix."""
    row = conn.execute(
        text(
            """
            SELECT after_state FROM ops.audit_log
            WHERE action = 'PRETRADE'
              AND (entity_id = :h OR after_state->>'result_hash' = :full
                   OR after_state->>'result_hash' LIKE :pfx)
            ORDER BY ts DESC
            LIMIT 1
            """
        ),
        {
            "h": result_hash[:32],
            "full": result_hash,
            "pfx": result_hash + "%",
        },
    ).mappings().first()
    if not row:
        return None
    state = row["after_state"]
    if isinstance(state, str):
        try:
            state = json.loads(state)
        except json.JSONDecodeError:
            return None
    return dict(state) if isinstance(state, dict) else None


def verify_pretrade_inputs(
    snapshot: dict[str, Any],
    *,
    symbol: str,
    side: str,
    as_of: str,
    portfolio: str | None,
    notional: str | None,
    qty: int | None,
) -> None:
    """Raise HTTP 422 if submit inputs disagree with hashed pretrade."""
    echo = snapshot.get("inputs_echo") or {}
    if not isinstance(echo, dict):
        echo = {}
    mismatches: list[str] = []
    if str(echo.get("symbol", "")).upper() != symbol.upper():
        mismatches.append("symbol")
    if str(echo.get("side", "")).upper() != side.upper():
        mismatches.append("side")
    snap_as_of = str(echo.get("as_of") or snapshot.get("data_as_of") or "")
    if snap_as_of and as_of and snap_as_of[:19] != as_of[:19]:
        mismatches.append("as_of")
    if portfolio is not None:
        snap_port = echo.get("portfolio") or echo.get("portfolio_id") or echo.get("portfolio_code")
        if snap_port is not None and str(snap_port) != str(portfolio):
            mismatches.append("portfolio")
    if qty is not None and echo.get("qty") is not None and int(echo["qty"]) != int(qty):
        mismatches.append("qty")
    if notional is not None and echo.get("notional") is not None:
        if str(echo["notional"]) != str(notional):
            mismatches.append("notional")
    if mismatches:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "error": "PRETRADE_INPUT_MISMATCH",
                "fields": mismatches,
                "message": "Submit inputs do not match hashed pretrade snapshot",
            },
        )
