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

export function BlotterPanel({ lang, refreshKey }: { lang: Lang; refreshKey: number }) {
  const [id, setId] = useState<string | null>(null);
  const list = useQuery({
    queryKey: ["sim-orders", refreshKey],
    queryFn: () => apiGet<{ items?: object[] } | object[]>("/sim/orders"),
  });
  const detail = useQuery({
    queryKey: ["sim-order", id],
    queryFn: () => apiGet<Record<string, unknown>>(`/sim/orders/${id}`),
    enabled: !!id,
  });
  const raw = list.data?.body.data;
  const rows = Array.isArray(raw) ? raw : (raw as { items?: object[] })?.items || [];
  const fills = (detail.data?.body.data?.fills as { ts?: string; qty?: number }[]) || [];

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%" }}>
      <PanelTitleStrip
        title={t(lang, "blotter.title")}
        quality={list.data?.body.quality}
        runId={list.data?.body.run_id}
        configHash={list.data?.body.engine_config_hash}
      />
      {list.isLoading ? <PanelState lang={lang} kind="loading" /> : null}
      <div className="ag-theme-alpine" style={{ height: 220 }}>
        <AgGridReact
          rowData={rows}
          columnDefs={[
            { field: "order_id", width: 100 },
            { field: "symbol", width: 90 },
            { field: "side", width: 70 },
            { field: "status", width: 100 },
            { field: "gate_overall", width: 100 },
          ] as ColDef[]}
          headerHeight={24}
          rowHeight={22}
          onRowClicked={(e) => setId(String((e.data as { order_id?: string | number })?.order_id ?? ""))}
        />
      </div>
      {id ? (
        <>
          <div style={{ padding: 8, color: "var(--muted)" }}>{t(lang, "bias.note")}</div>
          <ReactECharts
            style={{ height: 180 }}
            option={{
              xAxis: { type: "category", data: fills.map((f) => f.ts) },
              yAxis: { type: "value" },
              series: [{ type: "bar", data: fills.map((f) => f.qty || 0) }],
            }}
          />
          <pre style={{ fontFamily: "var(--font-mono)", padding: 8, margin: 0 }}>
            {JSON.stringify(detail.data?.body.data?.tca ?? detail.data?.body.data, null, 2)}
          </pre>
        </>
      ) : null}
      <DisclaimerFooter lang={lang} />
    </div>
  );
}
