"""TCA / order-detail insight — refused qty, gate recheck, 42 vs 43, meaning."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from undercurrent.api.insight.pack import InsightPack, f_int, f_num, pack

_PHANTOM_VI = "PHANTOM_REFUSED — thanh khoản ảo biến mất khi định khớp"
_PHANTOM_EN = "PHANTOM_REFUSED — phantom liquidity vanished at fill time"


def _band(pretrade: Mapping[str, Any], tca: Mapping[str, Any]) -> tuple[float, float] | None:
    band = pretrade.get("impact_bps") or tca.get("forecast_impact_bps")
    if isinstance(band, (list, tuple)) and len(band) >= 2:
        try:
            lo, hi = float(band[0]), float(band[1])
        except (TypeError, ValueError):
            return None
        if lo == 0 and hi == 0:
            return None
        return lo, hi
    return None


def _rel(is_bps: float, lo: float, hi: float) -> tuple[str, str]:
    if lo <= is_bps <= hi:
        return "trong", "inside"
    if is_bps < lo:
        return "thấp hơn", "below"
    return "cao hơn", "above"


def _meaning(rel: str, *, vi: bool) -> str:
    if rel in {"thấp hơn", "below"}:
        return (
            "có thể do mô phỏng vòng hở lạc quan hoặc mô hình dự báo cao hơn thực tế"
            if vi
            else "may reflect open-loop optimism or a forecast model that runs high"
        )
    if rel in {"trong", "inside"}:
        return (
            "Trong dải → kết quả nhất quán với dự báo"
            if vi
            else "Inside band → consistent with forecast"
        )
    return (
        "Cao hơn dải → chi phí thực tế vượt dự báo"
        if vi
        else "Above band → realized cost exceeds forecast"
    )


def order_detail_insight(
    tca: Mapping[str, Any] | None,
    pretrade: Mapping[str, Any] | None,
    *,
    order: Mapping[str, Any] | None = None,
    fills: Sequence[Mapping[str, Any]] | None = None,
    peer: Mapping[str, Any] | None = None,
) -> InsightPack:
    """Realized IS vs band + refused-liquidity explanation + gate note."""
    tca = dict(tca or {})
    pretrade = dict(pretrade or {})
    order = dict(order or {})
    fills_list = list(fills or [])

    if tca.get("filled_qty") is None and order.get("filled_qty") is not None:
        tca["filled_qty"] = order.get("filled_qty")
    if tca.get("target_qty") is None and order.get("qty") is not None:
        tca["target_qty"] = order.get("qty")
    rej = (
        tca.get("rejected_qty")
        or tca.get("phantom_refused_qty")
        or tca.get("refused_at_pull_qty")
        or tca.get("refused_qty")
    )
    if rej is not None:
        tca["rejected_qty"] = rej

    is_bps = tca.get("IS_bps") if tca.get("IS_bps") is not None else tca.get("is_bps")
    band = _band(pretrade, tca)

    gate_submit = str(order.get("gate_overall") or order.get("gate_at_submit") or "").upper()
    gate_now = str(
        order.get("gate_recheck") or pretrade.get("overall") or order.get("gate_overall") or ""
    ).upper()
    notes = str(order.get("notes") or "")

    rel_vi = rel_en = ""
    if is_bps is None and str(order.get("status") or "").upper() == "CANCELLED":
        conclusion_vi = "Không áp dụng (lệnh đã hủy)."
        conclusion_en = "Not applicable (order cancelled)."
    elif is_bps is None:
        conclusion_vi = "Chưa có chi phí thực hiện."
        conclusion_en = "No realized TCA yet."
    elif band is None:
        conclusion_vi = (
            f"Chi phí thực hiện {f_num(is_bps, 2, vi=True)} bps — "
            "chưa gắn dải dự báo."
        )
        conclusion_en = (
            f"Realized cost {f_num(is_bps)} bps — no forecast band attached."
        )
    else:
        lo, hi = band
        rel_vi, rel_en = _rel(float(is_bps), lo, hi)
        conclusion_vi = (
            f"Chi phí thực hiện {f_num(is_bps, 2, vi=True)} bps — "
            f"{rel_vi} dải dự báo {f_num(lo, 2, vi=True)}–{f_num(hi, 2, vi=True)} bps. "
            f"{_meaning(rel_vi, vi=True)}."
        )
        conclusion_en = (
            f"Realized cost {f_num(is_bps)} bps — "
            f"{rel_en} forecast band {f_num(lo)}–{f_num(hi)} bps. "
            f"{_meaning(rel_en, vi=False)}."
        )

    if peer and is_bps is not None and band is not None:
        p_tca_raw = peer.get("tca")
        p_tca: Mapping[str, Any] = (
            p_tca_raw if isinstance(p_tca_raw, Mapping) else peer
        )
        p_pre_raw = peer.get("pretrade")
        p_pre: Mapping[str, Any] = p_pre_raw if isinstance(p_pre_raw, Mapping) else {}
        p_is = (
            p_tca.get("IS_bps")
            if p_tca.get("IS_bps") is not None
            else p_tca.get("is_bps")
        )
        p_band = _band(p_pre, p_tca)
        if p_is is not None and p_band is not None:
            p_rel_vi, p_rel_en = _rel(float(p_is), p_band[0], p_band[1])
            my_rel_vi, my_rel_en = _rel(float(is_bps), band[0], band[1])
            pid = peer.get("order_id")
            conclusion_vi = (
                conclusion_vi.rstrip(".")
                + f". So với lệnh #{pid}: lệnh này {my_rel_vi} dải, "
                f"lệnh kia {p_rel_vi} dải."
            )
            conclusion_en = (
                conclusion_en.rstrip(".")
                + f". Vs order #{pid}: this one {my_rel_en} band, "
                f"peer {p_rel_en} band."
            )

    ev_parts_vi: list[str] = []
    ev_parts_en: list[str] = []
    filled = tca.get("filled_qty")
    target = tca.get("target_qty") or filled
    if filled is not None and target is not None:
        bit_vi = f"Khớp {f_int(filled, vi=True)}/{f_int(target, vi=True)}"
        bit_en = f"Filled {f_int(filled, vi=False)}/{f_int(target, vi=False)}"
        dur = tca.get("duration_min")
        if dur is None and fills_list:
            try:
                from datetime import datetime

                ts = [
                    datetime.fromisoformat(str(f["ts"]).replace("Z", "+00:00"))
                    for f in fills_list
                    if f.get("ts")
                ]
                if len(ts) >= 2:
                    dur = (max(ts) - min(ts)).total_seconds() / 60.0
            except (TypeError, ValueError):
                dur = None
        if dur is not None:
            bit_vi += f" trong {f_num(dur, 0, vi=True)} phút"
            bit_en += f" in {f_num(dur, 0)} min"
        fee = tca.get("fee_vnd")
        if fee is not None:
            try:
                fv = float(fee)
                if abs(fv) >= 1e6:
                    fee_s_vi = f"{f_num(fv / 1e6, 1, vi=True)} tr"
                    fee_s_en = f"{f_num(fv / 1e6, 1)}m"
                else:
                    fee_s_vi = f_int(fv, vi=True)
                    fee_s_en = f_int(fv, vi=False)
                bit_vi += f", phí {fee_s_vi}"
                bit_en += f", fees {fee_s_en}"
            except (TypeError, ValueError):
                pass
        ev_parts_vi.append(bit_vi)
        ev_parts_en.append(bit_en)

    if rej is not None and float(rej) > 0:
        rej_pct = None
        if filled is not None:
            denom = float(filled) + float(rej)
            if denom > 0:
                rej_pct = 100.0 * float(rej) / denom
        pct_vi = f" ({f_num(rej_pct, 1, vi=True)}%)" if rej_pct is not None else ""
        pct_en = f" ({f_num(rej_pct, 1)}%)" if rej_pct is not None else ""
        ev_parts_vi.append(
            f"{f_int(rej, vi=True)} cp{pct_vi} thanh khoản ảo biến mất khi định khớp "
            "→ kéo dài thời gian, không phải phần chưa khớp"
        )
        ev_parts_en.append(
            f"{f_int(rej, vi=False)} sh{pct_en} of phantom liquidity vanished at fill time "
            "→ extends duration, not unfilled residual"
        )

    if gate_submit == "PASS" and gate_now == "REJECT":
        ev_parts_vi.append(
            "Đạt lúc đặt · Từ chối khi kiểm tra lại (lỗi tỷ trọng đã sửa)"
        )
        ev_parts_en.append(
            "PASS at submit · REJECT on recheck (weight-check bug fixed)"
        )
    elif notes.upper() == "GATE_RECHECK_REJECT" or (
        "weight" in notes.lower()
        or "tỷ trọng" in notes.lower()
        or "before weight" in notes.lower()
    ):
        # Note code GATE_RECHECK_REJECT (never store English prose in DB)
        ev_parts_vi.append(
            "Đạt lúc đặt · Từ chối khi kiểm tra lại (lỗi tỷ trọng đã sửa)"
        )
        ev_parts_en.append(
            "PASS at submit · REJECT on recheck (weight-check bug fixed)"
        )

    refuse_reason = (
        order.get("refuse_reason")
        or tca.get("refuse_reason")
        or tca.get("refused_reason")
        or order.get("reject_reason")
    )
    already_phantom = any("thanh khoản ảo" in p for p in ev_parts_vi) or any(
        "phantom liquidity" in p.lower() for p in ev_parts_en
    )
    if refuse_reason:
        rr = str(refuse_reason)
        if "PHANTOM" in rr.upper() or "phantom" in rr.lower():
            # Vanished-liquidity sentence once (qty line above or this label)
            if not already_phantom:
                ev_parts_vi.append(_PHANTOM_VI)
                ev_parts_en.append(_PHANTOM_EN)
        else:
            ev_parts_vi.append(f"Lý do từ chối: {rr}")
            ev_parts_en.append(f"Refusal reason: {rr}")
    elif rej is not None and float(rej) > 0 and not already_phantom:
        ev_parts_vi.append(_PHANTOM_VI)
        ev_parts_en.append(_PHANTOM_EN)

    evidence_vi = ". ".join(ev_parts_vi) + ("." if ev_parts_vi else "")
    evidence_en = ". ".join(ev_parts_en) + ("." if ev_parts_en else "")

    cav_vi = (
        "mô phỏng vòng hở không có tác động vĩnh viễn nên kết quả thường lạc quan."
        if tca.get("open_loop_bias_note")
        else ""
    )
    cav_en = (
        "open-loop simulation has no permanent impact so results are usually optimistic."
        if tca.get("open_loop_bias_note")
        else ""
    )

    return pack(
        conclusion_vi=conclusion_vi,
        conclusion_en=conclusion_en,
        evidence_vi=evidence_vi,
        evidence_en=evidence_en,
        caveat_vi=cav_vi,
        caveat_en=cav_en,
    )
