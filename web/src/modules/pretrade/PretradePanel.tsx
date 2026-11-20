import { useState } from "react";
import { AgGridReact } from "ag-grid-react";
import type { ColDef } from "ag-grid-community";
import { apiPost } from "../../api/client";
import { ApiError } from "../../api/client";
import { PanelTitleStrip } from "../../components/PanelTitleStrip";
import { DisclaimerFooter } from "../../components/DisclaimerFooter";
import { t } from "../../i18n";
import type { Lang } from "../../state/prefs";
import { formatBps } from "../../format/bps";
import { formatVnd } from "../../format/vnd";
import { canSimSubmit } from "./submitGate";

type PretradeOut = {
  overall?: string;
  result_hash?: string;
  Q?: number;
  Q_vis?: number;
  minutes?: number;
  days?: number;
  impact_bps?: [number, number];
  cost_vnd?: [string, string];
  walk_levels?: { level: number; price: string; qty_taken: number }[];
  checks?: { name: string; severity: string; reason: string }[];
};

export function PretradePanel({ lang, date, slot }: { lang: Lang; date: string; slot: string }) {
  const [symbol, setSymbol] = useState("VIC");
  const [side, setSide] = useState<"BUY" | "SELL">("BUY");
  const [notional, setNotional] = useState("10000000000");
  const [limit, setLimit] = useState("");
  const [rho, setRho] = useState("0.10");
  const [portfolio, setPortfolio] = useState("sim_default");
  const [result, setResult] = useState<PretradeOut | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [env, setEnv] = useState<{ quality?: string; run_id?: string; hash?: string }>({});

  async function runPretrade() {
    setErr(null);
    try {
      const asOf = `${date}T${slot}:00+07:00`;
      const body: Record<string, unknown> = {
        symbol,
        side,
        as_of: asOf,
        portfolio,
        rho: Number(rho),
        notional,
      };
      if (limit) body.limit = limit;
      const { body: envBody } = await apiPost<PretradeOut>("/pretrade", body);
      setResult(envBody.data);
      setEnv({
        quality: envBody.quality,
        run_id: envBody.run_id || undefined,
        hash: envBody.pretrade_config_hash || envBody.engine_config_hash || undefined,
      });
    } catch (e) {
      setResult(null);
      setErr(e instanceof ApiError ? JSON.stringify(e.detail) : String(e));
    }
  }

  async function submitSim() {
    if (!result || !canSimSubmit(result.overall)) return;
    if (!window.confirm(t(lang, "pretrade.confirm"))) return;
    const asOf = `${date}T${slot}:00+07:00`;
    await apiPost("/sim/orders", {
      symbol,
      side,
      as_of: asOf,
      portfolio,
      notional,
      quantity: null,
      pretrade_result_hash: result.result_hash,
      rho: Number(rho),
      limit: limit || null,
    });
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%" }}>
      <PanelTitleStrip
        title={t(lang, "nav.pretrade")}
        dateSlot={`${date} ${slot}`}
        quality={env.quality}
        runId={env.run_id}
        configHash={env.hash}
      />
      <div style={{ display: "grid", gridTemplateColumns: "120px 1fr", gap: 4, padding: 8, maxWidth: 480 }}>
        <label>symbol</label>
        <input value={symbol} onChange={(e) => setSymbol(e.target.value)} />
        <label>side</label>
        <select value={side} onChange={(e) => setSide(e.target.value as "BUY" | "SELL")}>
          <option value="BUY">BUY</option>
          <option value="SELL">SELL</option>
        </select>
        <label>notional</label>
        <input value={notional} onChange={(e) => setNotional(e.target.value)} />
        <label>limit</label>
        <input value={limit} onChange={(e) => setLimit(e.target.value)} placeholder="optional" />
        <label>ρ</label>
        <input value={rho} onChange={(e) => setRho(e.target.value)} />
        <label>portfolio</label>
        <input value={portfolio} onChange={(e) => setPortfolio(e.target.value)} />
        <span />
        <button type="button" className="primary" onClick={() => void runPretrade()}>
          Pretrade
        </button>
      </div>
      {err ? <div style={{ color: "var(--down)", padding: 8 }}>{err}</div> : null}
      {result ? (
        <div style={{ padding: 8 }}>
          <div>
            overall {result.overall} · Q {result.Q} · Q_vis {result.Q_vis} · min {result.minutes} · days{" "}
            {result.days}
          </div>
          <div>
            impact bps [{formatBps(result.impact_bps?.[0])} , {formatBps(result.impact_bps?.[1])}] · cost{" "}
            {formatVnd(result.cost_vnd?.[0], lang)}–{formatVnd(result.cost_vnd?.[1], lang)}
          </div>
          <strong>{t(lang, "pretrade.walk")}</strong>
          <div className="ag-theme-alpine" style={{ height: 120 }}>
            <AgGridReact
              rowData={result.walk_levels || []}
              columnDefs={[
                { field: "level", width: 70 },
                { field: "price", width: 100 },
                { field: "qty_taken", width: 100 },
              ] as ColDef[]}
              headerHeight={24}
              rowHeight={22}
            />
          </div>
          <div className="ag-theme-alpine" style={{ height: 160, marginTop: 8 }}>
            <AgGridReact
              rowData={result.checks || []}
              columnDefs={[
                { field: "name", width: 160 },
                { field: "severity", width: 90 },
                { field: "reason", flex: 1 },
              ] as ColDef[]}
              headerHeight={24}
              rowHeight={22}
            />
          </div>
          <button
            type="button"
            className="primary"
            disabled={!canSimSubmit(result.overall)}
            onClick={() => void submitSim()}
            style={{ marginTop: 8 }}
          >
            {t(lang, "pretrade.submit")}
          </button>
        </div>
      ) : null}
      <DisclaimerFooter lang={lang} />
    </div>
  );
}
