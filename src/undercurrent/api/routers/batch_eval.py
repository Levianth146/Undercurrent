"""GET /v1/batch-eval/{run_id} — reads F007 JSON under reports/tca."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, status

from undercurrent.api.envelope import wrap

router = APIRouter(tags=["batch-eval"])
_HCM = ZoneInfo("Asia/Ho_Chi_Minh")
_DEFAULT_DIR = Path("reports/tca")


@router.get("/batch-eval/{run_id}")
def get_batch_eval(run_id: str) -> dict[str, Any]:
    # F007 writes `{stem}.json` under reports/tca; allow run_id as stem or substring.
    root = _DEFAULT_DIR
    if not root.is_dir():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown run_id")
    candidates = list(root.glob(f"*{run_id}*.json")) + list(root.glob(f"{run_id}.json"))
    if not candidates:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown run_id")
    path = sorted(candidates)[0]
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to read batch-eval artifact",
        ) from exc
    data = {
        "buckets": payload.get("buckets") or payload.get("tables") or payload,
        "bias": payload.get("bias") or payload.get("open_loop_bias"),
        "coverage": payload.get("coverage"),
        "refused_share": payload.get("refused_share") or payload.get("refused_share_pct"),
        "path": str(path),
    }
    return wrap(
        data,
        data_as_of=datetime.now(_HCM),
        mode="REPLAY",
        source="NEO",
        quality="OK",
        run_id=run_id,
    )
