"""ForeignFlowModule — FORMULAS §A on closed 60 s equity bars (event-time)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from undercurrent.analytics.alerts import (
    AlertExplanation,
    AlertLifecycle,
    FuturesContext,
    alert_to_row,
    assign_severity,
    class_direction,
)
from undercurrent.analytics.foreign_flow import (
    FLOW_SPIKE,
    MIXED,
    BarMetricResult,
    CusumSessionState,
    RankRow,
    absorption_flag,
    classify,
    compute_za,
    dnfv_from_bar,
    fshare,
    fshare_percentile,
    is_missing_data,
    r_run_sigma,
    rank_equities,
    room_tight,
    room_utilization,
    sigma_1m_from_returns,
    sigma_from_daily,
)
from undercurrent.bars.builder import BarRow

HCM = ZoneInfo("Asia/Ho_Chi_Minh")
NO_SIGMA = "NO_SIGMA"


def _ff_cfg(analytics: dict[str, Any]) -> dict[str, Any]:
    return dict(analytics.get("foreign_flow") or {})


def _baseline_cfg(analytics: dict[str, Any]) -> dict[str, Any]:
    return dict(analytics.get("baseline") or {})


def _robust_cfg(analytics: dict[str, Any]) -> dict[str, Any]:
    return dict(analytics.get("robust") or {})


def is_equity_symbol(symbol: str) -> bool:
    """Heuristics: futures codes are alphanumeric long / start with digit."""
    if not symbol:
        return False
    if symbol[0].isdigit():
        return False
    if len(symbol) > 3 and any(ch.isdigit() for ch in symbol):
        return False
    return True


@dataclass
class SymbolAState:
    cusum: CusumSessionState = field(default_factory=CusumSessionState)
    alerts: AlertLifecycle | None = None
    dnfv_history: list[float] = field(default_factory=list)
    fshare_history: list[float] = field(default_factory=list)
    mid_history: list[float] = field(default_factory=list)
    room_remaining: float | None = None
    room_total: float | None = None
    last_result: BarMetricResult | None = None
    max_abs_z: float = 0.0
    max_s_pos: float = 0.0
    max_s_neg: float = 0.0


@dataclass
class ModuleASummary:
    alerts_total: int
    alerts_per_symbol: dict[str, int]
    max_abs_z: float
    max_s_pos: float
    max_s_neg: float

    def line(self) -> str:
        top = sorted(self.alerts_per_symbol.items(), key=lambda kv: (-kv[1], kv[0]))[:8]
        top_s = ",".join(f"{s}:{n}" for s, n in top) if top else "-"
        return (
            f"module_a_sanity alerts={self.alerts_total} "
            f"max_|zA|={self.max_abs_z:.3f} max_S+={self.max_s_pos:.3f} "
            f"max_S-={self.max_s_neg:.3f} top=[{top_s}]"
        )


@dataclass
class ForeignFlowModule:
    """Process 60 s CONT equity bars for one session."""

    session_date: date
    config_hash: str
    run_id: str
    analytics: dict[str, Any]
    prior_dnfv_by_slot: dict[tuple[str, int], list[float]] = field(default_factory=dict)
    prior_fshare_by_slot: dict[tuple[str, int], list[float]] = field(default_factory=dict)
    sigma_d_by_symbol: dict[str, float] = field(default_factory=dict)
    room_asof: dict[str, tuple[float | None, float | None]] = field(default_factory=dict)
    futures_context: FuturesContext = field(default_factory=FuturesContext)
    z_a_day_by_symbol: dict[str, float | None] = field(default_factory=dict)
    _states: dict[str, SymbolAState] = field(default_factory=dict)
    metrics: list[dict[str, Any]] = field(default_factory=list)
    alerts: list[dict[str, Any]] = field(default_factory=list)
    _results_by_ts: dict[datetime, list[tuple[str, BarMetricResult]]] = field(
        default_factory=dict
    )
    summary: ModuleASummary | None = None

    def _state(self, symbol: str) -> SymbolAState:
        st = self._states.get(symbol)
        if st is None:
            ff = _ff_cfg(self.analytics)
            st = SymbolAState(
                alerts=AlertLifecycle(
                    cooldown_min=float(ff.get("cooldown_min", 10)),
                    min_hold_bars=int(ff.get("alert_min_hold_bars", 3)),
                )
            )
            self._states[symbol] = st
        return st

    def on_bar(self, bar: BarRow) -> BarMetricResult | None:
        if bar.bar_sec != 60:
            return None
        if not is_equity_symbol(bar.symbol):
            return None

        ff = _ff_cfg(self.analytics)
        bl = _baseline_cfg(self.analytics)
        rob = _robust_cfg(self.analytics)
        k = float((ff.get("cusum") or {}).get("k", 0.5))
        h = float((ff.get("cusum") or {}).get("h", 4.0))
        z_clip = float((ff.get("cusum") or {}).get("z_clip", ff.get("z_clip", 5.0)))
        stealth_c = float(ff.get("stealth_c", 1.0))
        fshare_min = float(ff.get("fshare_min_pct", 0.6))
        spike_z = float(ff.get("spike_z", 3.5))
        room_thr = float(ff.get("room_tight", 0.95))
        day_z_high = float(ff.get("day_z_high", 2.0))
        s_floor = float(ff.get("s_floor_vnd", 50_000_000))
        n_min = int(bl.get("min_points", 30))
        mad_scale = float(rob.get("mad_scale", 1.4826))
        iqr_scale = float(rob.get("iqr_scale", 1.349))

        st = self._state(bar.symbol)
        flags = list(bar.quality_flags or [])
        missing = is_missing_data(flags)
        no_trade = "no_trade" in flags
        dnfv = dnfv_from_bar(
            bar.f_buy_val,
            bar.f_sell_val,
            quality_flags=flags,
            no_trade=no_trade,
        )
        fs = None if missing else fshare(bar.f_buy_val, bar.f_sell_val, bar.val)

        rr, rt = self.room_asof.get(bar.symbol, (None, None))
        if rr is not None:
            st.room_remaining = rr
        if rt is not None:
            st.room_total = rt
        ru = room_utilization(st.room_remaining, st.room_total)
        is_room_tight = room_tight(ru, threshold=room_thr)

        warmup: list[str] = []
        slot = int(bar.slot)
        prior = list(self.prior_dnfv_by_slot.get((bar.symbol, slot), []))
        if len(prior) < n_min:
            warmup.append("WARMUP_SAME_SESSION")
            sample = prior + list(st.dnfv_history)
        else:
            sample = prior

        z_a: float | None = None
        eligible = not missing and dnfv is not None
        if eligible and dnfv is not None:
            z_a, z_flag = compute_za(
                dnfv,
                sample,
                n_min=n_min,
                mad_scale=mad_scale,
                iqr_scale=iqr_scale,
                s_floor_vnd=s_floor,
            )
            if z_flag:
                warmup.append(z_flag)

        # σ_1m — never use 0; fallback to daily or NO_SIGMA
        rets: list[float] = []
        mids = st.mid_history
        for i in range(1, len(mids)):
            if mids[i - 1] > 0 and mids[i] > 0:
                rets.append(math.log(mids[i] / mids[i - 1]))
        sigma_1m = sigma_1m_from_returns(rets, mad_scale=mad_scale)
        if sigma_1m is not None and sigma_1m <= 0.0:
            sigma_1m = None
        if sigma_1m is None:
            sd = self.sigma_d_by_symbol.get(bar.symbol)
            if sd is not None and sd > 0.0:
                sigma_1m = sigma_from_daily(sd)
                warmup.append("SIGMA_FROM_DAILY")
            else:
                warmup.append(NO_SIGMA)

        no_sigma = NO_SIGMA in warmup

        st.cusum.step(
            z_a,
            k=k,
            h=h,
            mid=bar.mid_px,
            eligible=eligible and z_a is not None,
            z_clip=z_clip,
            dnfv=dnfv if eligible else None,
        )
        # R_run / σ_run from the dominant CUSUM leg's true run start (S left 0)
        dom_bars, _dom_dnfv, dom_mid = st.cusum.labelled_run(st.cusum.run_side)
        r_run, sigma_run = r_run_sigma(
            mid_now=bar.mid_px,
            mid_before_run=dom_mid,
            n_bars=max(dom_bars, 1) if st.cusum.run_side else 0,
            sigma_1m=sigma_1m,
        )
        if st.cusum.run_side is None:
            r_run, sigma_run = None, None
        if sigma_run is not None and sigma_run <= 0.0:
            sigma_run = None
            r_run = None

        fshare_sample = list(self.prior_fshare_by_slot.get((bar.symbol, slot), []))
        if "WARMUP_SAME_SESSION" in warmup:
            fshare_sample = fshare_sample + list(st.fshare_history)
        fpct = fshare_percentile(fs, fshare_sample) if fs is not None else None

        cls = None
        if eligible and z_a is not None:
            # classification requiring σ blocked when NO_SIGMA
            if no_sigma:
                # FLOW_SPIKE still allowed (no σ needed)
                if abs(z_a) >= spike_z and st.cusum.s_pos <= h and st.cusum.s_neg <= h:
                    cls = FLOW_SPIKE
            else:
                cls = classify(
                    s_pos=st.cusum.s_pos,
                    s_neg=st.cusum.s_neg,
                    z_a=z_a,
                    r_run=r_run,
                    sigma_run=sigma_run,
                    fshare_pct=fpct,
                    h=h,
                    stealth_c=stealth_c,
                    fshare_min_pct=fshare_min,
                    spike_z=spike_z,
                )

        if is_room_tight and "ROOM_TIGHT" not in flags:
            flags.append("ROOM_TIGHT")

        details: dict[str, Any] = {}
        if cls == FLOW_SPIKE and dnfv is not None:
            details["spike_z"] = z_a
            details["spike_dir"] = "BUY" if dnfv > 0 else "SELL"
        if no_sigma:
            details["suppress_reason"] = NO_SIGMA
        if ru is not None:
            details["ru"] = ru
        if is_room_tight:
            details["room_tight"] = True

        if z_a is not None:
            st.max_abs_z = max(st.max_abs_z, abs(z_a))
        st.max_s_pos = max(st.max_s_pos, st.cusum.s_pos)
        st.max_s_neg = max(st.max_s_neg, st.cusum.s_neg)

        result = BarMetricResult(
            dnfv=dnfv,
            z_a=z_a,
            s_pos=st.cusum.s_pos,
            s_neg=st.cusum.s_neg,
            r_run=r_run,
            sigma_run=sigma_run,
            fshare=fs,
            fshare_pct=fpct,
            ru=ru,
            class_name=cls,
            quality_flags=flags,
            warmup=warmup,
            details=details,
        )
        st.last_result = result

        self.metrics.extend(
            result.metric_rows(
                ts=bar.bar_end,
                symbol=bar.symbol,
                session_date=self.session_date,
                config_hash=self.config_hash,
            )
        )

        assert st.alerts is not None
        data_hcm = bar.bar_end.astimezone(HCM).isoformat()
        # MIXED / FLOW_SPIKE never open a directional classification alert
        class_for_alert = None if cls in (FLOW_SPIKE, MIXED) else cls
        # no classification alerts without σ
        if no_sigma:
            class_for_alert = None
        absorp = absorption_flag(
            class_name=class_for_alert or cls,
            r_run=r_run,
            sigma_run=sigma_run,
            stealth_c=stealth_c,
        )
        exp = AlertExplanation(
            dnfv_vnd=dnfv,
            z_a=z_a,
            s_pos=st.cusum.s_pos,
            s_neg=st.cusum.s_neg,
            h=h,
            r_run=r_run,
            c_sigma_run=(stealth_c * sigma_run) if sigma_run is not None else None,
            stealth_c=stealth_c,
            fshare_pct=fpct,
            ru=ru,
            room_tight=is_room_tight,
            baseline_n=len(sample),
            baseline_window=(
                "WARMUP_SAME_SESSION" if "WARMUP_SAME_SESSION" in warmup else "slot_prior_sessions"
            ),
            data_time_hcm=data_hcm,
            quality_flags=flags,
            futures_context=self.futures_context,
            warmup=warmup,
            suppress_reason=NO_SIGMA if no_sigma else None,
            absorption=absorp,
        )
        block = (
            (z_a is None and eligible)
            or ("INSUFFICIENT_BASELINE" in warmup)
            or ("DEGENERATE_BASELINE" in warmup)
        )
        # Window = labelled-side run (last bar S_label=0 → this bar), not hysteresis hold
        # and not the opposite leg's restart.
        label_dir = class_direction(class_for_alert) if class_for_alert else None
        if label_dir == "acc":
            run_bars, run_dnfv, _ = st.cusum.labelled_run("pos")
        elif label_dir == "dist":
            run_bars, run_dnfv, _ = st.cusum.labelled_run("neg")
        else:
            run_bars, run_dnfv, _ = st.cusum.labelled_run(st.cusum.run_side)
        if run_bars > 0:
            exp = exp.model_copy(
                update={
                    "window_min": int(run_bars),
                    "n_bars": int(run_bars),
                    "window_dnfv_vnd": float(run_dnfv),
                }
            )
        sev = assign_severity(
            class_for_alert or FLOW_SPIKE,
            z_a_day=self.z_a_day_by_symbol.get(bar.symbol),
            day_z_high=day_z_high,
            warmup=warmup,
            class_direction=class_direction(class_for_alert) if class_for_alert else None,
        )
        if not missing:
            st.alerts.on_bar_class(
                cls=class_for_alert,
                ts=bar.bar_end,
                explanation=exp,
                severity=sev if class_for_alert else "WARN",
                block_alerts=block,
            )
            if cls == FLOW_SPIKE and dnfv is not None and not block:
                st.alerts.on_spike(ts=bar.bar_end, dnfv=dnfv, explanation=exp)

        if eligible and dnfv is not None:
            st.dnfv_history.append(dnfv)
        if fs is not None:
            st.fshare_history.append(fs)
        if bar.mid_px is not None:
            st.mid_history.append(float(bar.mid_px))

        bucket = self._results_by_ts.setdefault(bar.bar_end, [])
        bucket.append((bar.symbol, result))
        return result

    def finalize_alerts(self) -> list[dict[str, Any]]:
        """Flush in-memory OpenAlert objects once (one DB row each)."""
        rows: list[dict[str, Any]] = []
        for sym, st in self._states.items():
            if st.alerts is None:
                continue
            for a in st.alerts.export():
                rows.append(
                    alert_to_row(
                        a,
                        symbol=sym,
                        session_date=self.session_date,
                        run_id=self.run_id,
                        config_hash=self.config_hash,
                    )
                )
        self.alerts = rows
        return rows

    def build_summary(self) -> ModuleASummary:
        per: dict[str, int] = {}
        for row in self.alerts:
            s = str(row["symbol"])
            per[s] = per.get(s, 0) + 1
        max_z = max((st.max_abs_z for st in self._states.values()), default=0.0)
        max_sp = max((st.max_s_pos for st in self._states.values()), default=0.0)
        max_sn = max((st.max_s_neg for st in self._states.values()), default=0.0)
        self.summary = ModuleASummary(
            alerts_total=len(self.alerts),
            alerts_per_symbol=per,
            max_abs_z=max_z,
            max_s_pos=max_sp,
            max_s_neg=max_sn,
        )
        return self.summary

    def process_bars(self, bars: Sequence[BarRow]) -> None:
        ordered = sorted(
            (b for b in bars if b.bar_sec == 60),
            key=lambda b: (b.bar_end, b.symbol),
        )
        for b in ordered:
            self.on_bar(b)
        self.finalize_alerts()
        self.build_summary()

    def ranking_at(self, as_of: datetime) -> list[RankRow]:
        latest: dict[str, BarMetricResult] = {}
        for ts, rows in sorted(self._results_by_ts.items()):
            if ts > as_of:
                break
            for sym, res in rows:
                latest[sym] = res
        rank_rows = [
            RankRow(
                symbol=sym,
                class_name=(
                    None
                    if res.class_name in (FLOW_SPIKE, MIXED)
                    else res.class_name
                ),
                s_pos=res.s_pos,
                s_neg=res.s_neg,
                z_a=res.z_a,
                warmup_or_degraded=bool(res.warmup),
            )
            for sym, res in latest.items()
        ]
        return rank_equities(rank_rows)
