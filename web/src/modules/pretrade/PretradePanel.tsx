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
import { PretradeIdleContext } from "./PretradeIdleContext";
import { PretradeCostCurve } from "./PretradeCostCurve";
import { PretradeCostSurface } from "./PretradeCostSurface";

function defaultAsOf(date: string, slot: string): string {
  return `${date}T${slot}:00+07:00`;
}

export function PretradePanel({ lang, date, slot }: { lang: Lang; date: string; slot: string }) {
  const [ticket, setTicket] = useState<PretradeTicket>(() => ({
    symbol: "VIC",
    side: "BUY",
    notional: "10000000000",
    qty: "",
    useQty: false,
    limit: "",
    rho: "0.10",
    portfolio: "sim_default",
    asOf: defaultAsOf(date, slot),
  }));
  const [result, setResult] = useState<(PretradeOut & { quick_read?: { vi?: string; en?: string } }) | null>(
    null,
  );
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [env, setEnv] = useState<{ quality?: string; run_id?: string; hash?: string }>({});
  const defaultAsOfRef = useRef(defaultAsOf(date, slot));

  useEffect(() => {
    const nextDefault = defaultAsOf(date, slot);
    const prevDefault = defaultAsOfRef.current;
    setTicket((prev) => (prev.asOf === prevDefault ? { ...prev, asOf: nextDefault } : prev));
    defaultAsOfRef.current = nextDefault;
  }, [date, slot]);

  async function runPretrade() {
    setErr(null);
    setBusy(true);
    try {
      const body: Record<string, unknown> = {
        symbol: ticket.symbol,
        side: ticket.side,
        as_of: ticket.asOf,
        portfolio: ticket.portfolio,
        rho: Number(ticket.rho),
      };
      if (ticket.useQty) body.quantity = Number(ticket.qty);
      else body.notional = ticket.notional;
      if (ticket.limit) body.limit = ticket.limit;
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
      {!result ? (
        <PretradeIdleContext
          lang={lang}
          symbol={ticket.symbol}
          asOf={ticket.asOf}
          portfolio={ticket.portfolio}
        />
      ) : null}
      {err ? <div style={{ color: "var(--down)", padding: 8 }}>{err}</div> : null}
      {result ? (
        <div
          className="uc-panel-grow"
          style={{
            display: "flex",
            flexDirection: "row",
            flex: "1 1 auto",
            minHeight: 0,
            gap: 12,
          }}
          data-testid="pretrade-result-layout"
        >
          <div
            style={{
              flex: "1 1 42%",
              minWidth: 280,
              minHeight: 0,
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
            <PretradeResults
              lang={lang}
              result={result}
              onSubmit={() => void submitSim()}
              section="left"
            />
          </div>
          <div
            style={{
              flex: "1 1 58%",
              minWidth: 0,
              minHeight: 0,
              display: "flex",
              flexDirection: "column",
              gap: 8,
              overflow: "auto",
            }}
          >
            <div className="uc-chart-host" style={{ flex: "1 1 260px", minHeight: 260 }}>
              {curve}
            </div>
            <PretradeResults
              lang={lang}
              result={result}
              onSubmit={() => void submitSim()}
              section="right"
            />
            {surface}
          </div>
        </div>
      ) : (
        <div
          className="uc-panel-grow"
          style={{
            display: "flex",
            flexDirection: "row",
            flex: "1 1 auto",
            minHeight: 0,
            gap: 12,
            alignItems: "stretch",
          }}
        >
          <div style={{ borderRight: "1px solid var(--grid)", overflow: "auto", flex: "0 0 380px" }}>
            <PretradeForm
              lang={lang}
              ticket={ticket}
              onChange={setTicket}
              onRun={() => void runPretrade()}
              busy={busy}
            />
          </div>
          <div
            style={{
              flex: 1,
              minWidth: 0,
              minHeight: 260,
              display: "flex",
              flexDirection: "column",
              gap: 0,
            }}
            data-testid="pretrade-idle-right"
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
              data-testid="pretrade-idle-forecast"
            >
              <span>{t(lang, "blotter.forecast")}: —</span>
              <span>IS: —</span>
              <span>{t(lang, "pretrade.minutes")}: —</span>
            </div>
            <div
              className="uc-chart-row"
              style={{ flex: "1 1 auto", minHeight: 260, gap: 8 }}
            >
              <div className="uc-chart-host" style={{ flex: "1 1 50%", minHeight: 260 }}>
                {curve}
              </div>
              <div style={{ flex: "1 1 50%", minHeight: 260, display: "flex", flexDirection: "column" }}>
                {surface}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
