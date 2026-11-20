import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AgGridReact } from "ag-grid-react";
import type { ColDef } from "ag-grid-community";
import ReactECharts from "echarts-for-react";
import { apiGet } from "../../api/client";
import { PanelTitleStrip } from "../../components/PanelTitleStrip";
import { DisclaimerFooter } from "../../components/DisclaimerFooter";
import { PanelState } from "../../components/PanelState";
import { t } from "../../i18n";
import type { Lang } from "../../state/prefs";
import { isValidSlot } from "../../state/slot";

type RankRow = { symbol?: string; class?: string; zA?: number; S_plus?: number; S_minus?: number };

export function ForeignPanel({
  lang,
  date,
  slot,
  onSlot,
  refreshKey,
}: {
  lang: Lang;
  date: string;
  slot: string;
  onSlot: (s: string) => void;
  refreshKey: number;
}) {
  const [symbol, setSymbol] = useState<string | null>(null);
  const ranking = useQuery({
    queryKey: ["foreign", date, slot, refreshKey],
    queryFn: () => apiGet<{ ranking?: RankRow[]; rows?: RankRow[] }>(`/foreign/${date}?at=${encodeURIComponent(slot)}`),
    enabled: isValidSlot(slot),
  });
  const series = useQuery({
    queryKey: ["foreign-series", date, symbol, refreshKey],
    queryFn: () => apiGet<{ items?: { ts?: string; z?: number; flow?: number }[] }>(`/foreign/${date}/${symbol}`),
    enabled: !!symbol,
  });

  const rows =
    ranking.data?.body.data?.ranking ||
    ranking.data?.body.data?.rows ||
    (Array.isArray(ranking.data?.body.data) ? (ranking.data?.body.data as RankRow[]) : []);

  const points = series.data?.body.data?.items || [];

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%" }}>
      <PanelTitleStrip
        title={t(lang, "nav.foreign")}
        dateSlot={`${date} ${slot}`}
        quality={ranking.data?.body.quality}
        runId={ranking.data?.body.run_id}
        configHash={ranking.data?.body.engine_config_hash}
        stageHint={ranking.data?.body.stage_hint}
        dqFlags={ranking.data?.body.dq_flags}
      />
      <div style={{ padding: 4, display: "flex", gap: 8 }}>
        <label>
          {t(lang, "foreign.slot")}{" "}
          <input value={slot} onChange={(e) => onSlot(e.target.value)} style={{ width: 64 }} />
        </label>
      </div>
      {!isValidSlot(slot) ? <PanelState lang={lang} kind="error" detail="slot" /> : null}
      {ranking.isLoading ? <PanelState lang={lang} kind="loading" /> : null}
      <div className="ag-theme-alpine" style={{ height: 240 }}>
        <AgGridReact
          rowData={rows as object[]}
          columnDefs={[
            { field: "rank", width: 70 },
            { field: "symbol", width: 90, pinned: "left" },
            { field: "class", width: 100 },
            { field: "S_plus", headerName: "S+", width: 80 },
            { field: "S_minus", headerName: "S−", width: 80 },
            { field: "zA", headerName: "|zA|", width: 80 },
            { field: "warmup", width: 100 },
            { field: "quality", width: 90 },
          ] as ColDef[]}
          headerHeight={24}
          rowHeight={22}
          onRowClicked={(e) => setSymbol(String((e.data as RankRow | undefined)?.symbol || ""))}
        />
      </div>
      {symbol ? (
        <ReactECharts
          style={{ height: 220 }}
          option={{
            backgroundColor: "transparent",
            grid: { left: 40, right: 20, top: 20, bottom: 30 },
            xAxis: { type: "category", data: points.map((p) => p.ts), axisLabel: { color: "#8a939c" } },
            yAxis: { type: "value", axisLabel: { color: "#8a939c" }, splitLine: { lineStyle: { color: "#262b31" } } },
            series: [
              {
                type: "line",
                showSymbol: false,
                data: points.map((p) => p.z ?? p.flow ?? 0),
                lineStyle: { width: 1 },
              },
            ],
          }}
        />
      ) : null}
      <DisclaimerFooter lang={lang} />
    </div>
  );
}
