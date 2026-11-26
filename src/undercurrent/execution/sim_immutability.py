"""Immutability of finished sim results across REPLAY runs (FORMULAS §S3 provenance).

A FILLED / PARTIAL_EOD order's fills, status and TCA are fixed for a given result key
``{sim_logic, config_hash, pretrade_result_hash, bronze_neo_fp}``. REPLAY may recompute
them (that is the determinism check) but persists only when:

* there is no finished stored result, or it predates result keys (legacy, no ``meta``);
* ``MODULE_LOGIC_VERSION["sim"]`` was bumped since it was stored;
* it belongs to another config partition (``exec.sim_fill`` is per config_hash).

An identical result is skipped (fill ids and TCA stay byte-identical). A different result
under the same sim logic raises :class:`SimResultDrift` before anything is written.
The key is stored in ``exec.sim_order.tca -> 'meta'``, outside the hashed TCA payload.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Literal

from sqlalchemy import text
from sqlalchemy.engine import Connection

TERMINAL_STATUSES = frozenset({"FILLED", "PARTIAL_EOD"})
RESULT_KEY_FIELDS = ("sim_logic", "config_hash", "pretrade_result_hash", "bronze_neo_fp")
_INPUT_FIELDS = ("pretrade_result_hash", "bronze_neo_fp")

Decision = Literal["WRITE", "SKIP_IDENTICAL", "DRIFT"]
CanonFill = tuple[str, str, int, str]


class SimResultDrift(RuntimeError):  # noqa: N818 — domain name used in DQ issue_type
    """A finished order's result changed while MODULE_LOGIC["sim"] did not."""

    def __init__(self, details: list[dict[str, Any]]) -> None:
        self.details = details
        oids = ", ".join(str(d.get("order_id")) for d in details)
        super().__init__(f"SIM_RESULT_DRIFT orders=[{oids}]")


@dataclass(frozen=True)
class SimResultView:
    """Comparable result of one order: status, TCA hash, canonical fills, stored key."""

    status: str
    tca_hash: str | None
    fills: tuple[CanonFill, ...]
    meta: Mapping[str, Any] | None = None


def result_key(
    *,
    sim_logic: str,
    config_hash: str,
    pretrade_result_hash: str,
    bronze_neo_fp: str,
) -> dict[str, str]:
    return {
        "sim_logic": str(sim_logic),
        "config_hash": str(config_hash),
        "pretrade_result_hash": str(pretrade_result_hash or ""),
        "bronze_neo_fp": str(bronze_neo_fp or ""),
    }


def _money2(v: Any) -> str:
    """NUMERIC(18,2) as stored by exec.sim_fill (VND)."""
    dec = v if isinstance(v, Decimal) else Decimal(str(v))
    return str(dec.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def canon_fills(rows: Iterable[Any]) -> tuple[CanonFill, ...]:
    """(ts UTC ISO, px 2dp, qty shares, fee 2dp VND), sorted — same for memory and DB."""
    out: list[CanonFill] = []
    for r in rows:
        if isinstance(r, Mapping):
            ts, px, qty, fee = r["ts"], r["px"], r["qty"], r["fee_vnd"]
        elif isinstance(r, tuple):
            ts, px, qty, fee = r
        else:  # FillSlice
            ts, px, qty, fee = r.ts, r.px, r.qty, r.fee_vnd
        if not isinstance(ts, datetime):
            msg = f"fill ts must be datetime, got {type(ts).__name__}"
            raise TypeError(msg)
        out.append((ts.astimezone(UTC).isoformat(), _money2(px), int(qty), _money2(fee)))
    return tuple(sorted(out))


def decide(
    stored: SimResultView | None, new: SimResultView, key: Mapping[str, str]
) -> tuple[Decision, str]:
    """WRITE / SKIP_IDENTICAL / DRIFT for one order, with a human-readable reason."""
    if stored is None or stored.status not in TERMINAL_STATUSES or not stored.tca_hash:
        return "WRITE", "no finished stored result"
    meta = dict(stored.meta or {})
    if not meta:
        return "WRITE", "legacy stored result without result key"
    if meta.get("sim_logic") != key.get("sim_logic"):
        return "WRITE", f"sim logic bumped {meta.get('sim_logic')} → {key.get('sim_logic')}"
    if meta.get("config_hash") != key.get("config_hash"):
        return "WRITE", "new config_hash partition"
    diffs = [
        name
        for name, a, b in (
            ("status", stored.status, new.status),
            ("tca_hash", stored.tca_hash, new.tca_hash),
            ("fills", stored.fills, new.fills),
        )
        if a != b
    ]
    if not diffs:
        return "SKIP_IDENTICAL", ""
    changed = [k for k in _INPUT_FIELDS if str(meta.get(k) or "") != str(key.get(k) or "")]
    cls = f"INPUTS_CHANGED[{','.join(changed)}]" if changed else "LOGIC_DRIFT"
    return "DRIFT", f"{cls}: {','.join(diffs)} differ under {key.get('sim_logic')}"


def _as_dict(v: Any) -> dict[str, Any] | None:
    if isinstance(v, dict):
        return v
    if isinstance(v, str) and v:
        import json

        parsed = json.loads(v)
        return parsed if isinstance(parsed, dict) else None
    return None


def load_stored_result(
    conn: Connection, *, order_id: int, config_hash: str
) -> tuple[SimResultView | None, str]:
    """Stored result for (order, config partition) + the order's pretrade result_hash."""
    row = (
        conn.execute(
            text("SELECT status, tca, pretrade FROM exec.sim_order WHERE order_id = :o"),
            {"o": order_id},
        )
        .mappings()
        .first()
    )
    if row is None:
        return None, ""
    pre = _as_dict(row.get("pretrade")) or {}
    pre_hash = str(pre.get("result_hash") or "")
    tca = _as_dict(row.get("tca"))
    fills = (
        conn.execute(
            text(
                "SELECT ts, px, qty, fee_vnd FROM exec.sim_fill "
                "WHERE order_id = :o AND config_hash = :h"
            ),
            {"o": order_id, "h": config_hash},
        )
        .mappings()
        .all()
    )
    view = SimResultView(
        status=str(row.get("status") or ""),
        tca_hash=(str(tca["tca_hash"]) if tca and tca.get("tca_hash") else None),
        fills=canon_fills(fills),
        meta=(tca or {}).get("meta") if tca else None,
    )
    return view, pre_hash


__all__ = [
    "RESULT_KEY_FIELDS",
    "SimResultDrift",
    "SimResultView",
    "canon_fills",
    "decide",
    "load_stored_result",
    "result_key",
]
