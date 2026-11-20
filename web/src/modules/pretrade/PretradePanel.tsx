import { useEffect, useRef, useState } from "react";
import { apiPost, ApiError } from "../../api/client";
import { PanelTitleStrip } from "../../components/PanelTitleStrip";
import { QuickRead } from "../../components/QuickRead";
import { t } from "../../i18n";
import type { Lang } from "../../state/prefs";
import { canSimSubmit } from "./submitGate";
import { PretradeForm, type PretradeTicket } from "./PretradeForm";
import { PretradeResults, type PretradeOut } from "./PretradeResults";
import { PretradeIdleContext } from "./PretradeIdleContext";
import { PretradeCostCurve } from "./PretradeCostCurve";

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
      <QuickRead lang={lang} payload={result?.quick_read} />
      {!result ? (
        <PretradeIdleContext
          lang={lang}
          symbol={ticket.symbol}
          asOf={ticket.asOf}
          portfolio={ticket.portfolio}
        />
      ) : null}
      <div
        className="uc-panel-grow"
        style={{ display: "flex", flex: "1 1 auto", minHeight: 0, gap: 12 }}
      >
        <div style={{ borderRight: "1px solid var(--grid)", overflow: "auto", flex: "0 0 280px" }}>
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
            minHeight: 0,
            display: "flex",
            flexDirection: "column",
            gap: 8,
          }}
        >
          {err ? <div style={{ color: "var(--down)", padding: 8 }}>{err}</div> : null}
          {result ? (
            <>
              <div style={{ flex: "0 1 45%", minHeight: 0, overflow: "auto" }}>
                <PretradeResults lang={lang} result={result} onSubmit={() => void submitSim()} />
              </div>
              <div className="uc-chart-host" style={{ flex: "1 1 220px", minHeight: 0 }}>
                {curve}
              </div>
            </>
          ) : (
            <div className="uc-chart-host" style={{ flex: "1 1 220px", minHeight: 0 }}>
              {curve}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
