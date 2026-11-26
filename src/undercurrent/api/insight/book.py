"""Book quick-read — PULL counts, LIQUIDITY_TRAP lead, calm STALE wording."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from undercurrent.api.insight.pack import InsightPack, bold, f_int, f_ty, pack

_HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def _clock_hhmm(ts: Any) -> str:
    if isinstance(ts, datetime):
        dt = ts if ts.tzinfo is not None else ts.replace(tzinfo=ZoneInfo("UTC"))
        return dt.astimezone(_HCM).strftime("%H:%M")
    s = str(ts or "").strip()
    if not s:
        return "—"
    cand = s.replace("Z", "+00:00")
    if " " in cand and "T" not in cand[:20]:
        cand = cand.replace(" ", "T", 1)
    try:
        dt = datetime.fromisoformat(cand)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=ZoneInfo("UTC"))
        return dt.astimezone(_HCM).strftime("%H:%M")
    except (TypeError, ValueError):
        pass
    import re

    m = re.search(r"(\d{2}:\d{2})", s)
    return m.group(1) if m else "—"


def _pull_qty(e: Mapping[str, Any]) -> int:
    raw = e.get("details")
    det: dict[str, Any] = raw if isinstance(raw, dict) else {}
    for k in ("pulled_net", "net_cancel", "net_cancelled_qty"):
        if det.get(k) is not None:
            try:
                return int(det[k])
            except (TypeError, ValueError):
                pass
    return 0


def _vnd(e: Mapping[str, Any]) -> float:
    qty = _pull_qty(e)
    try:
        px = float(e.get("price") or 0)
    except (TypeError, ValueError):
        px = 0.0
    if qty and px:
        return float(qty) * px
    return 0.0


def _group_pulls(
    pulls: list[Mapping[str, Any]],
) -> list[tuple[str, str, int, float]]:
    buckets: dict[tuple[str, str], list[Mapping[str, Any]]] = defaultdict(list)
    for e in pulls:
        buckets[(str(e.get("symbol") or "—"), _clock_hhmm(e.get("ts")))].append(e)
    out = [
        (sym, hhmm, len(items), sum(_vnd(x) for x in items))
        for (sym, hhmm), items in buckets.items()
    ]
    out.sort(key=lambda t: t[3], reverse=True)
    return out


def _trap_info(
    alerts: list[Mapping[str, Any]],
) -> tuple[str, str, int, str, str] | None:
    """(sym, hhmm, n_pulls, side_vi, side_en) for leading LIQUIDITY_TRAP."""
    traps = [
        a
        for a in alerts
        if "LIQUIDITY_TRAP" in str(a.get("alert_type") or a.get("kind") or "").upper()
    ]
    if not traps:
        return None
    a = traps[0]
    sym = str(a.get("symbol") or "—")
    ex_raw = a.get("explanation")
    ex: dict[str, Any] = ex_raw if isinstance(ex_raw, dict) else {}
    n = int(
        ex.get("pull_count_5m")
        or ex.get("n_pulls")
        or ex.get("pull_count")
        or len(ex.get("pull_event_ids") or [])
        or len(ex.get("events") or [])
        or 0
    )
    hhmm = _clock_hhmm(a.get("started_at") or a.get("ts") or ex.get("ts"))
    side = str(ex.get("side") or a.get("side") or "").upper()
    side_vi = "bán" if side == "ASK" else "mua" if side == "BID" else ""
    side_en = "ask" if side == "ASK" else "bid" if side == "BID" else ""
    return sym, hhmm, n, side_vi, side_en


def book_insight(
    payload: Mapping[str, Any],
    *,
    quality: str | None = None,
    dq_flags: list[str] | None = None,
) -> InsightPack:
    day_all = list(payload.get("day_pulls") or [])
    pulls = [e for e in day_all if str(e.get("kind") or "").upper() == "PULL"]
    reprices = [e for e in day_all if str(e.get("kind") or "").upper() == "REPRICE"]
    day_n = int(payload.get("day_pull_count") or 0) or len(pulls)
    reprice_n = int(payload.get("day_reprice_count") or 0) or len(reprices)
    full_n = payload.get("full_session_pull_count")
    try:
        full_n_i = int(full_n) if full_n is not None else None
    except (TypeError, ValueError):
        full_n_i = None
    stale_n = int(payload.get("STALE_BOOK_totals") or 0)
    alerts = list(payload.get("alerts") or [])
    at_slot = str(payload.get("at") or "").strip()
    # Defense in depth: drop alerts / pulls after the named slot
    if at_slot and len(at_slot) >= 4 and ":" in at_slot:

        def _hhmm_le(ts: Any, slot: str) -> bool:
            hhmm = _clock_hhmm(ts)
            if hhmm == "—" or len(hhmm) < 5:
                return False
            return hhmm <= slot

        alerts = [
            a
            for a in alerts
            if _hhmm_le(a.get("started_at") or a.get("ts"), at_slot)
        ]
        day_all = [e for e in day_all if _hhmm_le(e.get("ts"), at_slot)]
        pulls = [e for e in day_all if str(e.get("kind") or "").upper() == "PULL"]
        reprices = [e for e in day_all if str(e.get("kind") or "").upper() == "REPRICE"]
        day_n = len(pulls)
        # API day_reprice_count is already ≤ as-of; day_pulls may omit REPRICE rows
        reprice_n = int(payload.get("day_reprice_count") or 0) or len(reprices)
    # As-of prefix when viewing a clock slot (no look-ahead wording)
    asof_vi = f"Đến {at_slot}: " if at_slot else ""
    asof_en = f"As of {at_slot}: " if at_slot else ""
    # Whole-session figure only with explicit label (and only when it differs)
    sess_vi = ""
    sess_en = ""
    if (
        at_slot
        and full_n_i is not None
        and full_n_i > day_n
        and not bool(payload.get("whole_day"))
    ):
        sess_vi = f" Cả phiên: {full_n_i} lần rút."
        sess_en = f" Full session: {full_n_i} pulls."

    trap = _trap_info(alerts)
    trap_ids: set[int] = set()
    if trap:
        # Collect pull_event_ids so evidence skips the trap cluster
        for a in alerts:
            if "LIQUIDITY_TRAP" not in str(a.get("alert_type") or "").upper():
                continue
            ex = a.get("explanation") if isinstance(a.get("explanation"), dict) else {}
            for eid in ex.get("pull_event_ids") or []:
                try:
                    trap_ids.add(int(eid))
                except (TypeError, ValueError):
                    pass
        sym, hhmm, n_trap, side_vi, side_en = trap
        n_s = str(n_trap) if n_trap else "≥2"
        # Inclusive session total (day_n already includes trap pulls)
        if day_n > 0 and n_trap > 0:
            conclusion_vi = (
                f"{asof_vi}Bẫy thanh khoản {bold(sym)} {hhmm}"
                f"{(' phía ' + side_vi) if side_vi else ''}: "
                f"{n_s} lần rút trong 5 phút. "
                f"{day_n} lần rút đến lúc này, gồm {n_s} lần của bẫy."
                f"{sess_vi}"
            )
            conclusion_en = (
                f"{asof_en}Liquidity trap {bold(sym)} {hhmm}"
                f"{(' on ' + side_en) if side_en else ''}: "
                f"{n_s} pulls in 5 min. "
                f"{day_n} pulls so far, including the {n_s} trap pulls."
                f"{sess_en}"
            )
        else:
            conclusion_vi = (
                f"{asof_vi}Bẫy thanh khoản {bold(sym)} {hhmm}"
                f"{(' phía ' + side_vi) if side_vi else ''}: "
                f"{n_s} lần rút trong 5 phút.{sess_vi}"
            )
            conclusion_en = (
                f"{asof_en}Liquidity trap {bold(sym)} {hhmm}"
                f"{(' on ' + side_en) if side_en else ''}: "
                f"{n_s} pulls in 5 min.{sess_en}"
            )
    elif day_n <= 0:
        if reprice_n > 0:
            conclusion_vi = (
                f"{asof_vi}Không có rút lệnh lớn; {reprice_n} lần dời giá."
                f"{sess_vi}"
            )
            conclusion_en = (
                f"{asof_en}No large pulls; {reprice_n} reprices."
                f"{sess_en}"
            )
        else:
            conclusion_vi = f"{asof_vi}Không có rút lệnh lớn.{sess_vi}"
            conclusion_en = f"{asof_en}No large order pulls.{sess_en}"
    else:
        extra = f"; {reprice_n} lần dời giá" if reprice_n else ""
        extra_en = f"; {reprice_n} reprices" if reprice_n else ""
        conclusion_vi = (
            f"{asof_vi}{day_n} lần rút lệnh lớn{extra}.{sess_vi}"
        )
        conclusion_en = (
            f"{asof_en}{day_n} large order pulls{extra_en}.{sess_en}"
        )

    # Evidence: other pulls only — never re-list the trap cluster (ids + same symbol near trap)
    trap_sym = trap[0] if trap else None
    trap_hhmm = trap[1] if trap else None

    def _near_trap(sym: str, hhmm: str) -> bool:
        if not trap_sym or sym != trap_sym or not trap_hhmm or not hhmm:
            return False
        try:
            th, tm = (int(x) for x in trap_hhmm.split(":"))
            h, m = (int(x) for x in hhmm.split(":"))
            return abs((h * 60 + m) - (th * 60 + tm)) <= 5
        except (TypeError, ValueError):
            return hhmm == trap_hhmm

    ev_pulls = []
    for e in pulls:
        eid = e.get("event_id") or e.get("id")
        try:
            if eid is not None and int(eid) in trap_ids:
                continue
        except (TypeError, ValueError):
            pass
        sym = str(e.get("symbol") or "—")
        hhmm = _clock_hhmm(e.get("ts"))
        if _near_trap(sym, hhmm):
            continue
        ev_pulls.append(e)

    ev_vi: list[str] = []
    ev_en: list[str] = []
    for sym, hhmm, n, vnd in _group_pulls(ev_pulls)[:5]:
        if n > 1:
            ev_vi.append(f"{bold(sym)} {hhmm}: {n} lần, ~{f_ty(vnd, vi=True)}.")
            ev_en.append(f"{bold(sym)} {hhmm}: {n} pulls, ~{f_ty(vnd, vi=False)}.")
        else:
            ev_vi.append(f"{bold(sym)} {hhmm}: 1 lần, ~{f_ty(vnd, vi=True)}.")
            ev_en.append(f"{bold(sym)} {hhmm}: 1 pull, ~{f_ty(vnd, vi=False)}.")

    if reprice_n > 0:
        ev_vi.append(f"{reprice_n} lần dời giá.")
        ev_en.append(f"{reprice_n} reprices.")

    # STALE — calm, not alarming (feed re-sent prior book state)
    if stale_n > 0:
        ev_vi.append(
            f"Đã lọc {f_int(stale_n, vi=True)} khung dữ liệu gửi lại trạng thái cũ."
        )
        ev_en.append(
            f"Filtered {f_int(stale_n, vi=False)} feed frames that re-sent prior book state."
        )
    else:
        ev_vi.append("Không có khung dữ liệu gửi lại trạng thái cũ đáng kể.")
        ev_en.append("No material feed frames re-sending prior book state.")

    cav_vi = cav_en = ""
    if (quality or "").upper() == "DEGRADED":
        cav_vi = "chất lượng suy giảm."
        cav_en = "quality degraded."

    return pack(
        conclusion_vi=conclusion_vi,
        conclusion_en=conclusion_en,
        evidence_vi=" ".join(ev_vi),
        evidence_en=" ".join(ev_en),
        caveat_vi=cav_vi,
        caveat_en=cav_en,
    )
