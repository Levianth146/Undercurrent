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
import { formatBps } from "../../format/bps";
import { formatPrice } from "../../format/price";
import { formatQty } from "../../format/qty";
import { OrderDetail } from "./OrderDetail";
import { buildGridTheme, gridDefaultColDef } from "../../theme/agGridTheme";

type TcaBlob = {
  is_bps?: number;
  IS_bps?: number;
  fee_bps?: number;
  Fee_bps?: number;
  refused_qty?: number;
  phantom_refused_qty?: number;
  refused_cancel_qty?: number;
};

type OrderRow = {
  order_id?: string | number;
  symbol?: string;
  side?: string;
  status?: string;
  gate_overall?: string;
  qty?: number;
  filled_qty?: number;
  avg_px?: string | number;
  tca?: TcaBlob | null;
};

function tcaIsBps(t: TcaBlob | null | undefined): number | null {
  if (!t) return null;
  const v = t.is_bps ?? t.IS_bps;
  return v == null ? null : Number(v);
}
function tcaFeeBps(t: TcaBlob | null | undefined): number | null {
  if (!t) return null;
  const v = t.fee_bps ?? t.Fee_bps;
  return v == null ? null : Number(v);
}
function tcaRefusedQty(t: TcaBlob | null | undefined): number | null {
  if (!t) return null;
  const v = t.refused_qty ?? t.phantom_refused_qty ?? t.refused_cancel_qty;
  return v == null ? null : Number(v);
}

export function BlotterPanel({ lang, refreshKey }: { lang: Lang; refreshKey: number }) {
  const theme = useMemo(() => buildGridTheme("quartz"), []);
  const [id, setId] = useState<string | null>(null);
  const list = useQuery({
    queryKey: ["sim-orders", refreshKey],
    queryFn: () => apiGet<{ items?: OrderRow[] } | OrderRow[]>("/sim/orders"),
  });
  const detail = useQuery({
    queryKey: ["sim-order", id],
    queryFn: () => apiGet<Record<string, unknown>>(`/sim/orders/${id}`),
    enabled: !!id,
  });
  const raw = list.data?.body.data;
  const rows: OrderRow[] = Array.isArray(raw)
    ? raw
    : (raw as { items?: OrderRow[] })?.items || [];
  const d = detail.data?.body.data;
  const fills = (d?.fills as { ts?: string; qty?: number }[]) || [];
  const tcaRaw = (d?.tca as (TcaBlob & Record<string, unknown>) | null) || null;

  const cols = useMemo<ColDef<OrderRow>[]>(
    () => [
      { field: "order_id", headerName: t(lang, "col.orderId"), width: 90, cellClass: "uc-num" },
      { field: "symbol", headerName: t(lang, "col.symbol"), width: 80 },
      { field: "side", headerName: t(lang, "col.side"), width: 70 },
      { field: "status", headerName: t(lang, "col.status"), width: 90 },
      {
        field: "gate_overall",
        headerName: t(lang, "col.gate"),
        width: 80,
        valueFormatter: (p) => severityLabel(lang, p.value as string),
      },
      {
        field: "qty",
        headerName: t(lang, "col.qty"),
        width: 80,
        type: "rightAligned",
        cellClass: "uc-num",
        valueFormatter: (p) => formatQty(p.value as number | null | undefined, lang),
      },
      {
        field: "filled_qty",
        headerName: t(lang, "col.filled"),
        width: 90,
        type: "rightAligned",
        cellClass: "uc-num",
        valueGetter: (p) =>
          p.data?.filled_qty ??
          (p.data as { filled?: number } | undefined)?.filled ??
          null,
        valueFormatter: (p) => formatQty(p.value as number | null | undefined, lang),
      },
      {
        field: "avg_px",
        headerName: t(lang, "col.avgPx"),
        width: 110,
        type: "rightAligned",
        cellClass: "uc-num",
        valueFormatter: (p) => formatPrice(p.value as string | number | null | undefined, lang),
      },
      {
        colId: "is_bps",
        headerName: t(lang, "col.isBps"),
        width: 90,
        type: "rightAligned",
        cellClass: "uc-num",
        valueGetter: (p) => tcaIsBps(p.data?.tca),
        valueFormatter: (p) => formatBps(p.value as number | null | undefined),
      },
      {
        colId: "fee_bps",
        headerName: t(lang, "col.feeBps"),
        width: 90,
        type: "rightAligned",
        cellClass: "uc-num",
        valueGetter: (p) => tcaFeeBps(p.data?.tca),
        valueFormatter: (p) => formatBps(p.value as number | null | undefined),
      },
      {
        colId: "refused_qty",
        headerName: t(lang, "col.refusedQty"),
        width: 100,
        type: "rightAligned",
        cellClass: "uc-num",
        valueGetter: (p) => tcaRefusedQty(p.data?.tca),
        valueFormatter: (p) => formatQty(p.value as number | null | undefined, lang),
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
        <AgGridReact<OrderRow>
          theme={theme}
          rowData={rows}
          columnDefs={cols}
          defaultColDef={gridDefaultColDef}
          localeText={gridLocaleText(lang)}
          headerHeight={24}
          rowHeight={22}
          onRowClicked={(e) => setId(String(e.data?.order_id ?? ""))}
        />
      </div>
      {id ? (
        <OrderDetail
          lang={lang}
          fills={fills}
          tca={
            tcaRaw
              ? {
                  is_bps: tcaIsBps(tcaRaw),
                  fee_vnd: (tcaRaw.fee_vnd ?? tcaRaw.Fee_vnd) as
                    | string
                    | number
                    | null
                    | undefined,
                  refused_qty: tcaRefusedQty(tcaRaw),
                  refused_reason: (tcaRaw.refused_reason as string | null | undefined) ?? null,
                  forecast_bps: (tcaRaw.forecast_impact_bps ?? tcaRaw.forecast_bps) as
                    | [number, number]
                    | null
                    | undefined,
                  realized_bps: (tcaRaw.IS_bps ?? tcaRaw.realized_bps ?? tcaRaw.is_bps) as
                    | number
                    | null
                    | undefined,
                }
              : null
          }
        />
      ) : null}
      <DisclaimerFooter lang={lang} />
    </div>
  );
}
