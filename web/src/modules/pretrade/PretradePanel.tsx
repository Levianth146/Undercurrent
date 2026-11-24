import { useEffect, useRef, useState } from "react";
import { apiPost, ApiError } from "../../api/client";
import { PanelTitleStrip } from "../../components/PanelTitleStrip";
import { QuickRead } from "../../components/QuickRead";
import { t } from "../../i18n";
import type { Lang } from "../../state/prefs";
import { formatBps } from "../../format/bps";
import { formatPct } from "../../format/pct";
import { canSimSubmit } from "./submitGate";
import { PretradeForm, type PretradeTicket } from "./PretradeForm";
import { PretradeResults, type PretradeOut } from "./PretradeResults";
import { PretradeCostCurve } from "./PretradeCostCurve";
import { PretradeCostSurface } from "./PretradeCostSurface";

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

export function PretradePanel({ lang, date, slot }: { lang: Lang; date: string; slot: string }) {
  const [ticket, setTicket] = useState<PretradeTicket>(() => defaultTicket(date, slot));
  const [result, setResult] = useState<(PretradeOut & { quick_read?: { vi?: string; en?: string } }) | null>(
    null,
  );
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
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
      setEnv({
        quality: envBody.quality,
        run_id: envBody.run_id || undefined,
        hash: envBody.pretrade_config_hash || envBody.engine_config_hash || undefined,
      });
    } catch (e) {
      setResult(null);
      if (e instanceof ApiError) {
        const d = e.detail;
        setErr(typeof d === "string" ? d : t(lang, "state.error"));
      } else {
        setErr(t(lang, "state.error"));
      }
    } finally {
      setBusy(false);
    }
  }

  // Never idle-empty: auto-run defaults (VIC / Mua / 10 tỷ / ρ 0.10 / as_of = slot).
  useEffect(() => {
    const key = `${date}|${slot}`;
    if (autoKey.current === key) return;
    autoKey.current = key;
    const tkt = defaultTicket(date, slot);
    setTicket(tkt);
    void runPretrade(tkt);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- intentional on date/slot only
  }, [date, slot]);

  async function submitSim() {
    if (!result || !canSimSubmit(result.overall)) return;
    if (!window.confirm(t(lang, "pretrade.confirm"))) return;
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
    await apiPost("/sim/orders", body);
  }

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
            label: t(lang, "pretrade.impact"),
            value:
              result.impact_bps != null
                ? `${formatBps(result.impact_bps[0])}–${formatBps(result.impact_bps[1])}`
                : "—",
          },
          {
            label: t(lang, "pretrade.qVisPct"),
            value:
              result.pct_vis != null
                ? formatPct(Number(result.pct_vis), lang, { asFraction: true, digits: 1 })
                : "—",
          },
          {
            label: t(lang, "pretrade.minutes"),
            value: result.minutes != null ? String(result.minutes) : "—",
          },
          {
            label: t(lang, "col.severity"),
            value: result.overall || "—",
          },
        ]
      : undefined;

  const forecastBand =
    result?.impact_bps != null
      ? `${formatBps(result.impact_bps[0])}–${formatBps(result.impact_bps[1])}`
      : "—";
  const isTxt =
    result && "is_bps" in result && result.is_bps != null
      ? formatBps(Number((result as { is_bps?: number }).is_bps))
      : result?.overall || "—";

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
      />
      <QuickRead lang={lang} payload={result?.quick_read} stats={qrStats} />
      {err ? <div style={{ color: "var(--down)", padding: 8 }}>{err}</div> : null}

      {/* context strip + row: form (~380) | forecast + curve | surface; charts ≥300 */}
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
      >
        <div
          style={{
            flex: "0 0 auto",
            padding: "6px 8px",
            fontFamily: "var(--font-mono)",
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
            {ticket.useQty ? ticket.qty : "10 tỷ"} · ρ {ticket.rho}
          </span>
          <span>
            {t(lang, "blotter.forecast")}: {forecastBand}
          </span>
          <span>IS: {isTxt}</span>
          <span>
            {t(lang, "pretrade.minutes")}: {result?.minutes != null ? String(result.minutes) : "—"}
          </span>
        </div>
        <div
          style={{
            display: "flex",
            flexDirection: "row",
            flex: "1 1 auto",
            minHeight: 300,
            gap: 8,
            alignItems: "stretch",
          }}
        >
          <div
            style={{
              flex: "0 0 380px",
              minWidth: 320,
              maxWidth: 420,
              overflow: "auto",
              borderRight: "1px solid var(--grid)",
              display: "flex",
              flexDirection: "column",
            }}
          >
            <PretradeForm
              lang={lang}
              ticket={ticket}
              onChange={setTicket}
              onRun={() => void runPretrade()}
              busy={busy}
            />
            {result ? (
              <PretradeResults
                lang={lang}
                result={result}
                onSubmit={() => void submitSim()}
                section="left"
              />
            ) : null}
          </div>
          <div
            className="uc-chart-host"
            style={{ flex: "1 1 40%", minWidth: 0, minHeight: 300 }}
            data-testid="pretrade-cost-curve-host"
          >
            {curve}
          </div>
          <div
            style={{
              flex: "1 1 40%",
              minWidth: 0,
              minHeight: 300,
              display: "flex",
              flexDirection: "column",
            }}
            data-testid="pretrade-cost-surface-host"
          >
            {surface}
          </div>
        </div>
      </div>
    </div>
  );
}
