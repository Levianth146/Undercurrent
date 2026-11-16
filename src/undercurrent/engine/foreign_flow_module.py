"""ForeignFlowModule — FORMULAS §A on closed 60 s equity bars (event-time)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from undercurrent.analytics.alerts import (
    AlertExplanation,
    AlertLifecycle,
    FuturesContext,
    assign_severity,
    class_direction,
)
from undercurrent.analytics.foreign_flow import (
    FLOW_SPIKE,
    BarMetricResult,
    CusumSessionState,
    RankRow,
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

    def _state(self, symbol: str) -> SymbolAState:
        st = self._states.get(symbol)
        if st is None:
            ff = _ff_cfg(self.analytics)
            st = SymbolAState(
                alerts=AlertLifecycle(cooldown_min=float(ff.get("cooldown_min", 10)))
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
        stealth_c = float(ff.get("stealth_c", 1.0))
        fshare_min = float(ff.get("fshare_min_pct", 0.6))
        spike_z = float(ff.get("spike_z", 3.5))
        room_thr = float(ff.get("room_tight", 0.95))
        day_z_high = float(ff.get("day_z_high", 2.0))
        n_min = int(bl.get("min_points", 30))
        min_sessions = int(bl.get("min_sessions", 5))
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

        # room carry
        rr, rt = self.room_asof.get(bar.symbol, (None, None))
        if rr is not None:
            st.room_remaining = rr
        if rt is not None:
            st.room_total = rt
        ru = room_utilization(st.room_remaining, st.room_total)

        warmup: list[str] = []
        slot = int(bar.slot)
        prior = list(self.prior_dnfv_by_slot.get((bar.symbol, slot), []))
        # cold-start if few prior points from prior sessions
        if len(prior) < n_min:
            warmup.append("WARMUP_SAME_SESSION")
            sample = prior + list(st.dnfv_history)
        else:
            sample = prior
        # same-session expanding only when warm-up
        if "WARMUP_SAME_SESSION" in warmup:
            sample = prior + list(st.dnfv_history)

        z_a: float | None = None
        z_flag: str | None = None
        eligible = not missing and dnfv is not None
        if eligible and dnfv is not None:
            z_a, z_flag = compute_za(
                dnfv,
                sample,
                n_min=n_min,
                mad_scale=mad_scale,
                iqr_scale=iqr_scale,
            )
            if z_flag:
                warmup.append(z_flag)

        # σ_1m
        rets: list[float] = []
        mids = st.mid_history
        for i in range(1, len(mids)):
            if mids[i - 1] > 0 and mids[i] > 0:
                import math

                rets.append(math.log(mids[i] / mids[i - 1]))
        sigma_1m = sigma_1m_from_returns(rets, mad_scale=mad_scale)
        if sigma_1m is None and bar.symbol in self.sigma_d_by_symbol:
            sigma_1m = sigma_from_daily(self.sigma_d_by_symbol[bar.symbol])
            warmup.append("SIGMA_FROM_DAILY")

        st.cusum.step(
            z_a,
            k=k,
            h=h,
            mid=bar.mid_px,
            eligible=eligible and z_a is not None,
        )
        r_run, sigma_run = r_run_sigma(
            mid_now=bar.mid_px,
            mid_before_run=st.cusum.mid_before_run,
            n_bars=max(st.cusum.run_bars, 1) if st.cusum.run_side else 0,
            sigma_1m=sigma_1m,
        )
        if st.cusum.run_side is None:
            r_run, sigma_run = None, None

        fshare_sample = list(self.prior_fshare_by_slot.get((bar.symbol, slot), []))
        if "WARMUP_SAME_SESSION" in warmup:
            fshare_sample = fshare_sample + list(st.fshare_history)
        fpct = fshare_percentile(fs, fshare_sample) if fs is not None else None

        cls = None
        if eligible and z_a is not None:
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

        details: dict[str, Any] = {}
        if cls == FLOW_SPIKE and dnfv is not None:
            details["spike_z"] = z_a
            details["spike_dir"] = "BUY" if dnfv > 0 else "SELL"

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

        # persist metric rows (write-through)
        self.metrics.extend(
            result.metric_rows(
                ts=bar.bar_end,
                symbol=bar.symbol,
                session_date=self.session_date,
                config_hash=self.config_hash,
            )
        )

        # alerts
        assert st.alerts is not None
        data_hcm = bar.bar_end.astimezone(HCM).isoformat()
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
            room_tight=room_tight(ru, threshold=room_thr),
            baseline_n=len(sample),
            baseline_window=(
                "WARMUP_SAME_SESSION" if "WARMUP_SAME_SESSION" in warmup else "slot_prior_sessions"
            ),
            data_time_hcm=data_hcm,
            quality_flags=flags,
            futures_context=self.futures_context,
            warmup=warmup,
        )
        block = (z_a is None and eligible) or ("INSUFFICIENT_BASELINE" in warmup)
        class_for_alert = None if cls == FLOW_SPIKE else cls
        sev = assign_severity(
            class_for_alert or FLOW_SPIKE,
            z_a_day=self.z_a_day_by_symbol.get(bar.symbol),
            day_z_high=day_z_high,
            warmup=warmup,
            class_direction=class_direction(class_for_alert) if class_for_alert else None,
        )
        if not missing:
            for ev in st.alerts.on_bar_class(
                cls=class_for_alert,
                ts=bar.bar_end,
                explanation=exp,
                severity=sev if class_for_alert else "WARN",
                block_alerts=block,
            ):
                self._record_alert(bar.symbol, ev)
            if cls == FLOW_SPIKE and dnfv is not None and not block:
                for ev in st.alerts.on_spike(
                    ts=bar.bar_end, dnfv=dnfv, explanation=exp
                ):
                    self._record_alert(bar.symbol, ev)

        # update histories after bar (no look-ahead)
        if eligible and dnfv is not None:
            st.dnfv_history.append(dnfv)
        if fs is not None:
            st.fshare_history.append(fs)
        if bar.mid_px is not None:
            st.mid_history.append(float(bar.mid_px))

        bucket = self._results_by_ts.setdefault(bar.bar_end, [])
        bucket.append((bar.symbol, result))
        _ = min_sessions  # reserved for prior-session count gating
        return result

    def _record_alert(self, symbol: str, ev: Any) -> None:
        self.alerts.append(
            {
                "ts": ev.ts,
                "session_date": self.session_date,
                "symbol": symbol,
                "module": "A",
                "alert_type": ev.alert_type,
                "severity": ev.severity,
                "explanation": ev.explanation.model_dump(),
                "run_id": self.run_id,
                "config_hash": self.config_hash,
                "ended_at": ev.ended_at,
                "parent_alert_id": ev.parent_alert_id,
            }
        )

    def process_bars(self, bars: Sequence[BarRow]) -> None:
        ordered = sorted(
            (b for b in bars if b.bar_sec == 60),
            key=lambda b: (b.bar_end, b.symbol),
        )
        for b in ordered:
            self.on_bar(b)

    def ranking_at(self, as_of: datetime) -> list[RankRow]:
        # use last result per symbol at or before as_of
        latest: dict[str, BarMetricResult] = {}
        for ts, rows in sorted(self._results_by_ts.items()):
            if ts > as_of:
                break
            for sym, res in rows:
                latest[sym] = res
        rank_rows = [
            RankRow(
                symbol=sym,
                class_name=res.class_name if res.class_name != FLOW_SPIKE else None,
                s_pos=res.s_pos,
                s_neg=res.s_neg,
                z_a=res.z_a,
                warmup_or_degraded=bool(res.warmup),
            )
            for sym, res in latest.items()
        ]
        return rank_equities(rank_rows)
