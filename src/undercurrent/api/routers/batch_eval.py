"""GET /v1/batch-eval — list runs; GET /v1/batch-eval/{run_id} — F007 JSON under reports/tca."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, status

from undercurrent.api.envelope import wrap

router = APIRouter(tags=["batch-eval"])
_HCM = ZoneInfo("Asia/Ho_Chi_Minh")
_DEFAULT_DIR = Path("reports/tca")
# batch_accuracy-2026-11-16_2026-11-17-seed42.json  OR  …-2026-11-16-seed42.json
_STEM_RE = re.compile(
    r"batch_accuracy-(?P<dates>[\d_\-]+)-seed(?P<seed>\d+)$",
    re.IGNORECASE,
)


def _parse_stem(stem: str) -> dict[str, Any]:
    m = _STEM_RE.match(stem)
    dates: list[str] = []
    seed: int | None = None
    if m:
        raw = m.group("dates")
        # Prefer underscore-separated full dates; also accept single date
        dates = [p for p in raw.split("_") if re.fullmatch(r"\d{4}-\d{2}-\d{2}", p)]
        seed = int(m.group("seed"))
    return {"dates": dates, "seed": seed}


def _list_runs(root: Path) -> list[dict[str, Any]]:
    if not root.is_dir():
        return []
    out: list[dict[str, Any]] = []
    for path in sorted(root.glob("batch_accuracy-*.json"), reverse=True):
        meta = _parse_stem(path.stem)
        n_orders: int | None = None
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(payload.get("n"), int):
                n_orders = int(payload["n"])
            if not meta["dates"] and isinstance(payload.get("dates"), list):
                meta["dates"] = [str(d) for d in payload["dates"]]
            if meta["seed"] is None and payload.get("seed") is not None:
                meta["seed"] = int(payload["seed"])
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            payload = {}
        mtime = path.stat().st_mtime
        out.append(
            {
                "run_id": path.stem,
                "path": str(path),
                "dates": meta["dates"],
                "date_from": meta["dates"][0] if meta["dates"] else None,
                "date_to": meta["dates"][-1] if meta["dates"] else None,
                "seed": meta["seed"],
                "n_orders": n_orders,
                "mtime": mtime,
            }
        )
    out.sort(key=lambda r: float(r["mtime"]), reverse=True)
    return out


@router.get("/batch-eval")
def list_batch_eval() -> dict[str, Any]:
    runs = _list_runs(_DEFAULT_DIR)
    return wrap(
        {"runs": runs, "how_to": "make batch-eval DATES=2026-11-16,2026-11-17 N=300 SEED=42"},
        data_as_of=datetime.now(_HCM),
        mode="REPLAY",
        source="NEO",
        quality="OK" if runs else "NO_DATA",
    )


@router.get("/batch-eval/{run_id}")
def get_batch_eval(run_id: str) -> dict[str, Any]:
    # F007 writes `{stem}.json` under reports/tca; allow run_id as stem or substring.
    root = _DEFAULT_DIR
    if not root.is_dir():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown run_id")
    candidates = list(root.glob(f"*{run_id}*.json")) + list(root.glob(f"{run_id}.json"))
    # Prefer exact stem match
    exact = root / f"{run_id}.json"
    if exact.is_file():
        path = exact
    elif candidates:
        path = sorted(candidates)[0]
    else:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown run_id")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to read batch-eval artifact",
        ) from exc
    raw_buckets = (
        payload.get("buckets")
        or payload.get("tables")
        or payload.get("primary")
        or []
    )
    if not isinstance(raw_buckets, list):
        raw_buckets = []
    # Primary table repeats each ADV bucket × gate_overall (ALL/PASS/WARN/REJECT).
    # Surface the ALL slice only — one row per bucket.
    buckets = [
        b
        for b in raw_buckets
        if isinstance(b, dict)
        and str(b.get("gate_overall") or "ALL").upper() == "ALL"
    ]
    if not buckets:
        buckets = [b for b in raw_buckets if isinstance(b, dict)]

    def _wavg(key: str) -> float | None:
        num = 0.0
        den = 0.0
        for b in buckets:
            n = b.get("n")
            v = b.get(key)
            if n is None or v is None:
                continue
            try:
                nn = float(n)
                vv = float(v)
            except (TypeError, ValueError):
                continue
            if nn <= 0:
                continue
            num += vv * nn
            den += nn
        return (num / den) if den > 0 else None

    bias = payload.get("bias") or payload.get("open_loop_bias")
    if bias is None:
        bias = _wavg("bias")
    coverage = payload.get("coverage")
    if coverage is None:
        coverage = _wavg("coverage")
    refused = payload.get("refused_share") or payload.get("refused_share_pct")
    if refused is None:
        # Artifact stores percent 0–100; UI shows fraction-friendly 2 dp.
        r_pct = _wavg("mean_refused_cancel_share_pct")
        refused = (r_pct / 100.0) if r_pct is not None else None

    data = {
        "buckets": [
            {
                "name": b.get("bucket") or b.get("name"),
                "bucket": b.get("bucket") or b.get("name"),
                "n": b.get("n"),
                "bias_bps": b.get("bias"),
                "bias": b.get("bias"),
                "coverage": b.get("coverage"),
                "refused_share": (
                    (float(b["mean_refused_cancel_share_pct"]) / 100.0)
                    if b.get("mean_refused_cancel_share_pct") is not None
                    else None
                ),
            }
            for b in buckets
        ],
        "bias": bias,
        "coverage": coverage,
        "refused_share": refused,
        "dates": payload.get("dates"),
        "seed": payload.get("seed"),
        "n": payload.get("n"),
        "path": str(path),
        "run_id": path.stem,
    }
    return wrap(
        data,
        data_as_of=datetime.now(_HCM),
        mode="REPLAY",
        source="NEO",
        quality="OK",
        run_id=path.stem,
    )
