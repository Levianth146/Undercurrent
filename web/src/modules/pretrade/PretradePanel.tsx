import { useEffect, useRef, useState } from "react";
import { apiPost, ApiError } from "../../api/client";
import { PanelTitleStrip } from "../../components/PanelTitleStrip";
import { QuickRead } from "../../components/QuickRead";
import { t } from "../../i18n";
import { severityLabel } from "../../i18n/labels";
import type { Lang } from "../../state/prefs";
import { formatBps } from "../../format/bps";
import { formatQty } from "../../format/qty";
import { formatVnd } from "../../format/vnd";
import { canSimSubmit } from "./submitGate";
import { PretradeForm, type PretradeTicket } from "./PretradeForm";
import { PretradeResults, type PretradeOut } from "./PretradeResults";
import { PretradeCostCurve } from "./PretradeCostCurve";
import { PretradeCostSurface } from "./PretradeCostSurface";
import { whenLoaded } from "../../format/pending";
import { useAppMode } from "../../state/appMode";
import { limitKey } from "../../state/limitNotice";
import { formatPrice } from "../../format/price";
import { isLimitInvalid } from "./limitCheck";
import { useLimitCheck } from "./usePretradeContext";

function defaultAsOf(date: string, slot: string): string {
  return `${date}T${slot}:00+07:00`;
}

function defaultTicket(date: string, slot: string): PretradeTicket {
  return {
    symbol: "VIC",
    side: "BUY",
    notional: "10000000000",
    qty: "",
    useQty: false,
    limit: "",
    rho: "0.10",
    portfolio: "sim_default",
    asOf: defaultAsOf(date, slot),
  };
}

function sessionFromAsOf(asOf: string): string {
  const m = asOf.match(/^(\d{4}-\d{2}-\d{2})/);
  return m?.[1] || asOf.slice(0, 10);
}

type SubmittedOrder = {
  order_id?: number;
  status?: string;
  symbol?: string;
  side?: string;
  decision_ts?: string;
};

export function PretradePanel({ lang, date, slot }: { lang: Lang; date: string; slot: string }) {
  const [ticket, setTicket] = useState<PretradeTicket>(() => defaultTicket(date, slot));
  const [result, setResult] = useState<(PretradeOut & { quick_read?: { vi?: string; en?: string } }) | null>(
    null,
  );
  /** The ticket that produced `result`; the form may have changed since. */
  const [ran, setRan] = useState<PretradeTicket | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const { publicReadonly } = useAppMode();
  const [busy, setBusy] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [submitted, setSubmitted] = useState<SubmittedOrder | null>(null);
  const [submitErr, setSubmitErr] = useState<string | null>(null);
  const [cancelBusy, setCancelBusy] = useState(false);
  const [env, setEnv] = useState<{ quality?: string; run_id?: string; hash?: string }>({});
  const defaultAsOfRef = useRef(defaultAsOf(date, slot));
  const autoKey = useRef<string>("");

  useEffect(() => {
    const nextDefault = defaultAsOf(date, slot);
    const prevDefault = defaultAsOfRef.current;
    setTicket((prev) => (prev.asOf === prevDefault ? { ...prev, asOf: nextDefault } : prev));
    defaultAsOfRef.current = nextDefault;
  }, [date, slot]);

  async function runPretrade(tkt: PretradeTicket = ticket) {
    setErr(null);
    setBusy(true);
    try {
      const body: Record<string, unknown> = {
        symbol: tkt.symbol,
        side: tkt.side,
        as_of: tkt.asOf,
        portfolio: tkt.portfolio,
        rho: Number(tkt.rho),
      };
      if (tkt.useQty) body.quantity = Number(tkt.qty);
      else body.notional = tkt.notional;
      if (tkt.limit) body.limit = tkt.limit;
      const { body: envBody } = await apiPost<
        PretradeOut & { quick_read?: { vi?: string; en?: string } }
      >("/pretrade", body);
      setResult(envBody.data);
      setRan(tkt);
      setEnv({
        quality: envBody.quality,
        run_id: envBody.run_id || undefined,
        hash: envBody.pretrade_config_hash || envBody.engine_config_hash || undefined,
      });
    } catch (e) {
      setResult(null);
      const limit = limitKey(e);
      if (limit) {
        // Keep the key, so the message follows a later language switch.
        setErr(limit);
      } else if (e instanceof ApiError) {
        const d = e.detail;
        setErr(typeof d === "string" ? d : t(lang, "state.error"));
      } else {
        setErr(t(lang, "state.error"));
      }
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    const key = `${date}|${slot}`;
    if (autoKey.current === key) return;
    autoKey.current = key;
    const tkt = defaultTicket(date, slot);
    setTicket(tkt);
    void runPretrade(tkt);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [date, slot]);

  function openConfirm() {
    if (!result || !canSimSubmit(result.overall) || submitting) return;
    setSubmitErr(null);
    setConfirmOpen(true);
  }

  async function submitSim() {
    if (!result || !canSimSubmit(result.overall) || submitting) return;
    setSubmitting(true);
    setSubmitErr(null);
    try {
      const body: Record<string, unknown> = {
        symbol: ticket.symbol,
        side: ticket.side,
        as_of: ticket.asOf,
        portfolio: ticket.portfolio,
        pretrade_result_hash: result.result_hash,
        rho: Number(ticket.rho),
        limit: ticket.limit || null,
      };
      if (ticket.useQty) body.quantity = Number(ticket.qty);
      else body.notional = ticket.notional;
      const { body: envBody } = await apiPost<SubmittedOrder>("/sim/orders", body);
      setSubmitted(envBody.data || null);
      setConfirmOpen(false);
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) {
        const d = e.detail as { order_id?: number; status?: string; message?: string } | undefined;
        if (d?.order_id != null) {
          setSubmitted({
            order_id: d.order_id,
            status: d.status || "WORKING",
            symbol: ticket.symbol,
            side: ticket.side,
          });
          setConfirmOpen(false);
          setSubmitErr(
            lang === "en"
              ? `Already submitted — order #${d.order_id}`
              : `Đã đặt rồi — lệnh #${d.order_id}`,
          );
        } else {
          setSubmitErr(typeof d === "object" && d?.message ? d.message : t(lang, "state.error"));
        }
      } else if (e instanceof ApiError) {
        const d = e.detail;
        setSubmitErr(
          typeof d === "string"
            ? d
            : typeof d === "object" && d && "message" in d
              ? String((d as { message: string }).message)
              : t(lang, "state.error"),
        );
      } else {
        setSubmitErr(t(lang, "state.error"));
      }
    } finally {
      setSubmitting(false);
    }
  }

  const currentLimit = useLimitCheck(ticket);
  const ranLimit = useLimitCheck(ran ?? ticket);
  const walkEmptyReason =
    ran && ran.limit && ranLimit.blocksBook
      ? t(lang, `pretrade.walk.blocked.${ran.side}`)
          .replace("{limit}", formatPrice(ran.limit, lang))
          .replace("{best}", formatPrice(ranLimit.blocksBook.best, lang))
      : undefined;

  const curve = (
    <PretradeCostCurve
      lang={lang}
      symbol={ticket.symbol}
      side={ticket.side}
      asOf={ticket.asOf}
      rho={ticket.rho}
      currentNotional={ticket.useQty ? null : ticket.notional}
    />
  );
  const surface = (
    <PretradeCostSurface
      lang={lang}
      symbol={ticket.symbol}
      side={ticket.side}
      asOf={ticket.asOf}
      currentNotional={ticket.useQty ? null : ticket.notional}
      currentRho={ticket.rho}
    />
  );

  const qrStats =
    result != null
      ? [
          {
            label: t(lang, "pretrade.q"),
            value: result.Q != null ? formatQty(result.Q, lang) : "—",
          },
          {
            label: t(lang, "pretrade.qVis"),
            value: result.Q_vis != null ? formatQty(result.Q_vis, lang) : "—",
          },
          {
            label: t(lang, "pretrade.impact"),
            value:
              result.impact_bps != null
                ? `${formatBps(result.impact_bps[0])}–${formatBps(result.impact_bps[1])}`
                : "—",
          },
          {
            label: t(lang, "pretrade.depthMult"),
            value: (() => {
              const q = result.Q != null ? Number(result.Q) : null;
              const qv = result.Q_vis != null ? Number(result.Q_vis) : null;
              if (q == null || qv == null || !(qv > 0)) return "—";
              const m = q / qv;
              const loc = lang === "en" ? "en-US" : "vi-VN";
              return `${m.toLocaleString(loc, { maximumFractionDigits: 0 })}×`;
            })(),
          },
          {
            label: t(lang, "pretrade.minutes"),
            value: result.minutes != null ? String(result.minutes) : "—",
          },
          {
            label: t(lang, "col.severity"),
            value: severityLabel(lang, result.overall),
          },
        ]
      : undefined;

  const forecastBand =
    result?.impact_bps != null
      ? `${formatBps(result.impact_bps[0])}–${formatBps(result.impact_bps[1])}`
      : "—";
  // The first run starts in an effect, so "no result and no error yet" is also pending.
  const pending = busy || (!result && !err);
  const sess = sessionFromAsOf(ticket.asOf);
  const nextStep =
    lang === "en"
      ? `Playback: fills when session ${sess} is re-run (cycle). Real-time: fills in-session.`
      : `Phát lại: lệnh sẽ khớp khi chạy lại phiên ${sess} (cycle). Trực tiếp: khớp trong phiên.`;

  const [cancelConfirm, setCancelConfirm] = useState(false);

  return (
    <div className="uc-panel-stack" data-testid="pretrade-panel">
      <PanelTitleStrip
        lang={lang}
        title={t(lang, "nav.pretrade")}
        descKey="panel.desc.pretrade"
        dateSlot={`${date} ${slot}`}
        quality={env.quality}
        runId={env.run_id}
        configHash={env.hash}
        pending={pending}
      />
      <QuickRead lang={lang} payload={result?.quick_read} stats={qrStats} />

      {err ? (
        <div style={{ color: "var(--down)", padding: 8 }} data-testid="pretrade-error">
          {err.startsWith("limit.") ? t(lang, err) : err}
        </div>
      ) : null}
      {submitErr ? (
        <div style={{ color: "var(--warn)", padding: 8 }} data-testid="pretrade-submit-error">
          {submitErr}
        </div>
      ) : null}

      {submitted ? (
        <div
          data-testid="sim-order-card"
          style={{
            margin: 8,
            padding: 10,
            borderLeft: "3px solid var(--accent)",
            background: "var(--panel)",
            fontFamily: "var(--font-ui)",
            fontSize: 12,
          }}
        >
          <strong>
            {lang === "en" ? "Simulated order" : "Lệnh mô phỏng"} #{submitted.order_id}
          </strong>
          <div style={{ fontFamily: "var(--font-num)", marginTop: 4 }}>
            {submitted.symbol} ·{" "}
            {String(submitted.side || "").toUpperCase() === "SELL"
              ? t(lang, "order.side.SELL")
              : t(lang, "order.side.BUY")}{" "}
            ·{" "}
            {(() => {
              const st = String(submitted.status || "WORKING").toUpperCase();
              const key = `order.status.${st}`;
              const lab = t(lang, key);
              return lab !== key ? lab : st;
            })()}
          </div>
          <div style={{ marginTop: 6, color: "var(--muted)" }}>{nextStep}</div>
          {submitted.status === "WORKING" ? (
            <div style={{ marginTop: 8 }}>
              {!cancelConfirm ? (
                <button
                  type="button"
                  data-testid="sim-order-cancel"
                  disabled={cancelBusy}
                  onClick={() => setCancelConfirm(true)}
                >
                  {lang === "en" ? "Cancel order" : "Huỷ lệnh"}
                </button>
              ) : (
                <div data-testid="sim-cancel-confirm" style={{ display: "flex", gap: 8, alignItems: "center" }}>
                  <span>
                    {lang === "en"
                      ? `Cancel #${submitted.order_id}? Reserves will be released.`
                      : `Huỷ #${submitted.order_id}? Giải phóng ký quỹ.`}
                  </span>
                  <button
                    type="button"
                    className="primary"
                    disabled={cancelBusy}
                    onClick={() => {
                      setCancelConfirm(false);
                      void (async () => {
                        setCancelBusy(true);
                        try {
                          const { body: envBody } = await apiPost<SubmittedOrder>(
                            `/sim/orders/${submitted.order_id}/cancel`,
                            {},
                          );
                          setSubmitted(envBody.data || { ...submitted, status: "CANCELLED" });
                        } catch (e) {
                          if (e instanceof ApiError) {
                            const d = e.detail;
                            setSubmitErr(
                              typeof d === "string"
                                ? d
                                : typeof d === "object" && d && "message" in d
                                  ? String((d as { message: string }).message)
                                  : t(lang, "state.error"),
                            );
                          }
                        } finally {
                          setCancelBusy(false);
                        }
                      })();
                    }}
                  >
                    {lang === "en" ? "Confirm cancel" : "Xác nhận huỷ"}
                  </button>
                  <button type="button" onClick={() => setCancelConfirm(false)}>
                    {lang === "en" ? "Back" : "Quay lại"}
                  </button>
                </div>
              )}
            </div>
          ) : null}
        </div>
      ) : null}

      {confirmOpen && result ? (
        <div
          data-testid="pretrade-confirm-panel"
          style={{
            margin: 8,
            padding: 12,
            border: "1px solid var(--grid)",
            background: "var(--panel)",
            fontFamily: "var(--font-ui)",
            fontSize: 12,
          }}
        >
          <strong>{t(lang, "pretrade.confirm")}</strong>
          <ul style={{ margin: "8px 0", paddingLeft: 18 }}>
            <li>
              {ticket.symbol} ·{" "}
              {ticket.side === "BUY" ? t(lang, "pretrade.side.buy") : t(lang, "pretrade.side.sell")}
            </li>
            <li>
              {lang === "en" ? "Value" : "Giá trị"}:{" "}
              {ticket.useQty
                ? `${formatQty(ticket.qty, lang)} ${t(lang, "unit.shares")}`
                : formatVnd(ticket.notional, lang)}{" "}
              · ρ{" "}
              {Number(ticket.rho).toLocaleString(lang === "en" ? "en-US" : "vi-VN", {
                minimumFractionDigits: 2,
                maximumFractionDigits: 2,
              })}
            </li>
            <li>
              {t(lang, "blotter.forecast")}: {forecastBand}
            </li>
            <li>
              {lang === "en" ? "Gate" : "Cổng"}: {severityLabel(lang, result.overall)}
            </li>
            <li style={{ color: "var(--muted)" }}>
              {lang === "en" ? "Does not send to the market" : "Không gửi ra thị trường"}
            </li>
          </ul>
          <div className="uc-pretrade-btn-row">
            <button
              type="button"
              className="primary"
              disabled={submitting}
              data-testid="pretrade-confirm-yes"
              onClick={() => void submitSim()}
            >
              {submitting
                ? lang === "en"
                  ? "Submitting…"
                  : "Đang gửi…"
                : lang === "en"
                  ? "Confirm"
                  : "Xác nhận"}
            </button>
            <button
              type="button"
              disabled={submitting}
              data-testid="pretrade-confirm-no"
              onClick={() => setConfirmOpen(false)}
            >
              {lang === "en" ? "Cancel" : "Huỷ"}
            </button>
          </div>
        </div>
      ) : null}

      <div
        className="uc-panel-grow"
        style={{
          display: "flex",
          flexDirection: "column",
          flex: "1 1 auto",
          minHeight: 320,
          gap: 0,
        }}
        data-testid="pretrade-result-layout"
        data-result-q={result?.Q ?? undefined}
      >
        <div
          style={{
            flex: "0 0 auto",
            padding: "6px 8px",
            fontFamily: "var(--font-num)",
            fontSize: 12,
            borderBottom: "1px solid var(--grid)",
            display: "flex",
            gap: 16,
            flexWrap: "wrap",
          }}
          data-testid="pretrade-context-strip"
        >
          <span>
            {ticket.symbol} ·{" "}
            {ticket.side === "BUY" ? t(lang, "pretrade.side.buy") : t(lang, "pretrade.side.sell")} ·{" "}
            {ticket.useQty
              ? `${formatQty(ticket.qty, lang)} ${t(lang, "unit.shares")}`
              : formatVnd(ticket.notional, lang)}{" "}
            · ρ{" "}
            {Number(ticket.rho).toLocaleString(lang === "en" ? "en-US" : "vi-VN", {
              minimumFractionDigits: 2,
              maximumFractionDigits: 2,
            })}
          </span>
          <span>
            {t(lang, "blotter.forecast")}: {whenLoaded(lang, pending, forecastBand)}
          </span>
          <span>
            {t(lang, "pretrade.minutes")}:{" "}
            {whenLoaded(lang, pending, result?.minutes != null ? String(result.minutes) : "—")}
          </span>
        </div>
        <div className="uc-pretrade-layout-row">
          <div className="uc-pretrade-form-col">
            <PretradeForm
              lang={lang}
              ticket={ticket}
              onChange={setTicket}
              onRun={(tkt) => void runPretrade(tkt)}
              busy={busy}
            />
            {result ? (
              <PretradeResults
                lang={lang}
                result={result}
                onSubmit={publicReadonly ? undefined : openConfirm}
                submitDisabled={submitting || !!submitted || isLimitInvalid(currentLimit)}
                walkEmptyReason={walkEmptyReason}
                section="left"
              />
            ) : null}
          </div>
          <div className="uc-chart-host uc-pretrade-curve-col" data-testid="pretrade-cost-curve-host">
            {curve}
          </div>
          <div className="uc-pretrade-surface-col" data-testid="pretrade-cost-surface-host">
            {surface}
          </div>
        </div>
      </div>

      <div
        className="uc-sim-explainer"
        data-testid="pretrade-sim-explainer"
      >
        <strong>{lang === "en" ? "Simulation mechanism" : "Cơ chế mô phỏng"}</strong>
        <ol>
          <li>
            {lang === "en"
              ? "Run pre-trade (impact + gates)"
              : "Tính trước giao dịch (chi phí tác động + cổng hạn mức)"}
          </li>
          <li>{lang === "en" ? "Place simulated order (no market send)" : "Đặt lệnh mô phỏng (không gửi sàn)"}</li>
          <li>
            {lang === "en"
              ? "Fills on virtual book at ρ when replaying / in-session"
              : "Khớp theo ρ trên sổ ảo khi chạy lại phiên / trong phiên"}
          </li>
          <li>
            {lang === "en"
              ? "TCA vs forecast band"
              : "Đo chi phí thực hiện so với dải dự báo"}
          </li>
        </ol>
      </div>
    </div>
  );
}
