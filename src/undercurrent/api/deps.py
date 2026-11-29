"""FastAPI dependencies: DB, run resolution, pretrade hash verify."""

from __future__ import annotations

import json
from collections.abc import Generator
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from functools import lru_cache
from typing import Any, Literal
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

from undercurrent.api.public_mode import PUBLIC_DB_POOL
from undercurrent.common.settings import get_settings
from undercurrent.execution.integrity import active_engine_config_hash
from undercurrent.execution.pretrade import config_hash as pretrade_config_hash_fn
from undercurrent.execution.pretrade import load_fees, load_limits
from undercurrent.ops.stage_run import get_stage_run
from undercurrent.store.db import make_engine

Quality = Literal["OK", "DEGRADED", "STALE", "NO_DATA"]
_HCM = ZoneInfo("Asia/Ho_Chi_Minh")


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
    dq_flags: list[str] = field(default_factory=list)


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Process-wide SQLAlchemy Engine (one pool for the API process)."""
    if get_settings().public_readonly:
        return make_engine(pool_size=PUBLIC_DB_POOL, max_overflow=0)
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
    """Distinct run_id from alert ∪ book_event for (date, hash)."""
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


def _malformed_warn_count() -> int:
    try:
        from pathlib import Path

        import yaml

        root = Path(get_settings().analytics_config).resolve().parent
        raw = yaml.safe_load((root / "dq.yaml").read_text(encoding="utf-8")) or {}
        return int(raw.get("malformed_warn_count", 1))
    except Exception:  # noqa: BLE001
        return 1


def collect_dq_flags(conn: Connection, *, session_date: date) -> list[str]:
    """DQ reasons that force DEGRADED (or accompany STALE).

    Triggers: disconnects_during_cont > 0, feed_gap_bars > 0, NO_DATA/PARTIAL bars
    in CONT, MALFORMED at/above threshold, and any ``ops.dq_issue`` with severity
    WARN/ERROR (flagged by concrete ``issue_type``, never a generic bucket).
    """
    flags: list[str] = []

    warn_types = conn.execute(
        text(
            """
            SELECT DISTINCT issue_type
            FROM ops.dq_issue
            WHERE session_date = :d
              AND severity IN ('WARN', 'ERROR')
            ORDER BY issue_type
            """
        ),
        {"d": session_date},
    ).scalars().all()
    for t in warn_types:
        name = str(t)
        if name and name not in flags:
            flags.append(name)

    disc_n = conn.execute(
        text(
            """
            SELECT COUNT(*)::int FROM ops.dq_issue
            WHERE session_date = :d
              AND issue_type = 'WS_DISCONNECT'
            """
        ),
        {"d": session_date},
    ).scalar()
    if int(disc_n or 0) > 0 and "disconnects_during_cont" not in flags:
        # Prefer concrete type if present; else the session-level alias
        if "WS_DISCONNECT" not in flags:
            flags.append("disconnects_during_cont")

    gap_n = conn.execute(
        text(
            """
            SELECT COUNT(*)::int FROM analytics.bar
            WHERE session_date = :d
              AND quality_flags @> ARRAY['FEED_GAP']::text[]
            """
        ),
        {"d": session_date},
    ).scalar()
    if int(gap_n or 0) > 0 and "feed_gap_bars" not in flags:
        flags.append("feed_gap_bars")

    # NO_DATA / PARTIAL on CONT bars (bar_sec=60; quality_flags)
    for flag_name, arr in (
        ("NO_DATA", "NO_DATA"),
        ("PARTIAL", "PARTIAL"),
    ):
        n = conn.execute(
            text(
                f"""
                SELECT COUNT(*)::int FROM analytics.bar
                WHERE session_date = :d
                  AND bar_sec = 60
                  AND quality_flags @> ARRAY['{arr}']::text[]
                  AND (
                    (bar_end AT TIME ZONE 'Asia/Ho_Chi_Minh')::time >= TIME '09:15'
                    AND (bar_end AT TIME ZONE 'Asia/Ho_Chi_Minh')::time < TIME '11:30'
                    OR
                    (bar_end AT TIME ZONE 'Asia/Ho_Chi_Minh')::time >= TIME '13:00'
                    AND (bar_end AT TIME ZONE 'Asia/Ho_Chi_Minh')::time < TIME '14:30'
                  )
                """
            ),
            {"d": session_date},
        ).scalar()
        if int(n or 0) > 0 and flag_name not in flags:
            flags.append(flag_name)

    mal_n = conn.execute(
        text(
            """
            SELECT coalesce(sum( (details->>'count')::int ), count(*))::int
            FROM ops.dq_issue
            WHERE session_date = :d AND issue_type = 'MALFORMED'
            """
        ),
        {"d": session_date},
    ).scalar()
    if int(mal_n or 0) >= _malformed_warn_count() and "MALFORMED" not in flags:
        flags.append("MALFORMED")

    return flags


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

    table_ids = _distinct_run_ids(conn, session_date=session_date, engine_hash=h)
    if len(table_ids) > 1:
        raise DuplicateRunsError(session_date, h, table_ids)

    run_id: str | None = None
    oh_run = oh.get("run_id")
    oh_hash = oh.get("config_hash")
    if oh_run and (oh_hash is None or str(oh_hash) == h):
        run_id = str(oh_run)
        # stage_run path: still enforce table invariant
        if table_ids and run_id not in table_ids and len(table_ids) >= 1:
            # tables have a different sole id — treat as duplicate set
            merged = sorted({run_id, *table_ids})
            if len(merged) > 1:
                raise DuplicateRunsError(session_date, h, merged)
    else:
        if len(table_ids) == 1:
            run_id = table_ids[0]
        elif not _has_bars(conn, session_date=session_date, engine_hash=h):
            run_id = None
        else:
            run_id = None

    dq_flags = collect_dq_flags(conn, session_date=session_date)
    engine_ok = stage_status == "ok"
    if run_id is None:
        quality: Quality = "NO_DATA"
        hint = None
    elif not engine_ok:
        quality = "STALE"
        hint = {
            "engine_status": stage_status or "missing",
            "message": "Serving single run while engine stage is not ok",
        }
    elif dq_flags:
        quality = "DEGRADED"
        hint = None
    else:
        quality = "OK"
        hint = None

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
        dq_flags=dq_flags,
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
    """Load PRETRADE audit by exact ``after_state.result_hash`` match only."""
    row = conn.execute(
        text(
            """
            SELECT after_state FROM ops.audit_log
            WHERE action = 'PRETRADE'
              AND after_state->>'result_hash' = :full
            ORDER BY ts DESC
            LIMIT 1
            """
        ),
        {"full": result_hash},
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


def _norm_as_of(value: str) -> str:
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=_HCM)
    return dt.astimezone(_HCM).isoformat(timespec="seconds")


def active_pretrade_config_hash(*, portfolio_code: str) -> str:
    from undercurrent.execution.pretrade import default_paths

    limits_p, fees_p, _ = default_paths()
    return pretrade_config_hash_fn(load_limits(limits_p), load_fees(fees_p), portfolio_code)


def verify_pretrade_inputs(
    snapshot: dict[str, Any],
    *,
    symbol: str,
    side: str,
    as_of: str,
    portfolio: str,
    notional: str | None,
    qty: int | None,
    active_pretrade_hash: str,
) -> None:
    """Strict match: every field must be present in snapshot and equal."""
    echo = snapshot.get("inputs_echo")
    if not isinstance(echo, dict):
        echo = {}

    def _missing_or_ne(key: str, expected: Any, *, transform: Any = None) -> bool:
        if key not in echo or echo[key] is None:
            return True
        got = echo[key]
        if transform is not None:
            try:
                got = transform(got)
                expected = transform(expected)
            except (TypeError, ValueError):
                return True
        return bool(got != expected)

    mismatches: list[str] = []
    if _missing_or_ne("symbol", symbol.upper(), transform=lambda x: str(x).upper()):
        mismatches.append("symbol")
    if _missing_or_ne("side", side.upper(), transform=lambda x: str(x).upper()):
        mismatches.append("side")
    if "as_of" not in echo or echo["as_of"] is None:
        mismatches.append("as_of")
    else:
        try:
            if _norm_as_of(str(echo["as_of"])) != _norm_as_of(as_of):
                mismatches.append("as_of")
        except ValueError:
            mismatches.append("as_of")

    port_key = "portfolio" if "portfolio" in echo else "portfolio_id"
    if port_key not in echo or echo[port_key] is None:
        mismatches.append("portfolio")
    elif str(echo[port_key]) != str(portfolio):
        mismatches.append("portfolio")

    if qty is not None:
        if "quantity" not in echo or echo["quantity"] is None:
            mismatches.append("quantity")
        elif int(echo["quantity"]) != int(qty):
            mismatches.append("quantity")
    if notional is not None:
        if "notional_vnd" not in echo or echo["notional_vnd"] is None:
            mismatches.append("notional")
        elif str(echo["notional_vnd"]) != str(notional):
            mismatches.append("notional")

    snap_ch = snapshot.get("config_hash")
    if snap_ch is None and isinstance(echo, dict):
        snap_ch = echo.get("config_hash")
    if snap_ch is None:
        mismatches.append("config_hash")
    elif str(snap_ch) != str(active_pretrade_hash):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "error": "PRETRADE_CONFIG_CHANGED",
                "snapshot_config_hash": str(snap_ch),
                "active_pretrade_config_hash": active_pretrade_hash,
                "message": "Pretrade snapshot config_hash does not match active limits/fees",
            },
        )

    if mismatches:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "error": "PRETRADE_INPUT_MISMATCH",
                "fields": mismatches,
                "message": "Submit inputs do not match hashed pretrade snapshot",
            },
        )


def mid_from_snapshot(snapshot: dict[str, Any]) -> Decimal:
    """Require mid from inputs_echo.mid or top-level mid."""
    echo = snapshot.get("inputs_echo") if isinstance(snapshot.get("inputs_echo"), dict) else {}
    raw = echo.get("mid") if isinstance(echo, dict) else None
    if raw is None:
        raw = snapshot.get("mid")
    if raw is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "error": "MID_REQUIRED",
                "message": "Pretrade snapshot missing mid (inputs_echo.mid)",
            },
        )
    return Decimal(str(raw))
