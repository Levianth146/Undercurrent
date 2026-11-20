import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AgGridReact } from "ag-grid-react";
import type { ColDef } from "ag-grid-community";
import { apiGet } from "../../api/client";
import { PanelTitleStrip } from "../../components/PanelTitleStrip";
import { DisclaimerFooter } from "../../components/DisclaimerFooter";
import { PanelState } from "../../components/PanelState";
import { t } from "../../i18n";
import { gridLocaleText, severityLabel } from "../../i18n/labels";
import type { Lang } from "../../state/prefs";
import { OrderDetail } from "./OrderDetail";
import { buildGridTheme, gridDefaultColDef } from "../../theme/agGridTheme";

export function BlotterPanel({ lang, refreshKey }: { lang: Lang; refreshKey: number }) {
  const theme = useMemo(() => buildGridTheme("quartz"), []);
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
  const d = detail.data?.body.data;
  const fills = (d?.fills as { ts?: string; qty?: number }[]) || [];
  const tca = (d?.tca as Record<string, unknown>) || null;

  const cols = useMemo<ColDef[]>(
    () => [
      { field: "order_id", headerName: t(lang, "col.orderId"), width: 100, cellClass: "uc-num" },
      { field: "symbol", headerName: t(lang, "col.symbol"), width: 80 },
      { field: "side", headerName: t(lang, "col.side"), width: 70 },
      { field: "status", headerName: t(lang, "col.status"), width: 100 },
      {
        field: "gate_overall",
        headerName: t(lang, "col.gate"),
        width: 90,
        valueFormatter: (p) => severityLabel(lang, p.value as string),
      },
    ],
    [lang],
  );

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%" }}>
      <PanelTitleStrip
        lang={lang}
        title={t(lang, "blotter.title")}
        descKey="panel.desc.blotter"
        quality={list.data?.body.quality}
        runId={list.data?.body.run_id}
        configHash={list.data?.body.engine_config_hash}
      />
      {list.isLoading ? <PanelState lang={lang} kind="loading" /> : null}
      <div className="ag-theme-uc" style={{ height: 220 }}>
        <AgGridReact
          theme={theme}
          rowData={rows}
          columnDefs={cols}
          defaultColDef={gridDefaultColDef}
          localeText={gridLocaleText(lang)}
          headerHeight={24}
          rowHeight={22}
          onRowClicked={(e) =>
            setId(String((e.data as { order_id?: string | number })?.order_id ?? ""))
          }
        />
      </div>
      {id ? (
        <OrderDetail
          lang={lang}
          fills={fills}
          tca={
            tca
              ? {
                  is_bps: tca.is_bps as number | null | undefined,
                  fee_vnd: tca.fee_vnd as string | number | null | undefined,
                  refused_qty: tca.refused_qty as number | null | undefined,
                  refused_reason: tca.refused_reason as string | null | undefined,
                  forecast_bps: tca.forecast_bps as [number, number] | null | undefined,
                  realized_bps: tca.realized_bps as number | null | undefined,
                }
              : null
          }
        />
      ) : null}
      <DisclaimerFooter lang={lang} />
    </div>
  );
}
