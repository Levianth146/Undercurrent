import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AgGridReact } from "ag-grid-react";
import type { ColDef } from "ag-grid-community";
import { apiGet } from "../../api/client";
import { PanelTitleStrip } from "../../components/PanelTitleStrip";
import { PanelState } from "../../components/PanelState";
import { ChartFrame } from "../../components/ChartFrame";
import { t } from "../../i18n";
import { gridLocaleText, severityLabel } from "../../i18n/labels";
import type { Lang } from "../../state/prefs";
import { formatBps } from "../../format/bps";
import { formatPrice } from "../../format/price";
import { formatQty } from "../../format/qty";
import { OrderDetail } from "./OrderDetail";
import { fetchAllOrderFills } from "./fetchOrderFills";
import { buildGridTheme, gridDefaultColDef } from "../../theme/agGridTheme";
import { cssChartColors, monoTooltip } from "../../charts/ucChart";
import { resolveForecastBps } from "./orderDetailModel";
import { formatBpsTick, isChartYRange } from "./isChartYRange";

export { formatBpsTick, isChartYRange } from "./isChartYRange";

type TcaBlob = {
  is_bps?: number;
  IS_bps?: number;
  fee_bps?: number;
  Fee_bps?: number;
  refused_qty?: number;
  phantom_refused_qty?: number;
  refused_cancel_qty?: number;
  forecast_impact_bps?: number[];
  forecast_bps?: number[];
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
  pretrade?: { impact_bps?: number[] } | null;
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
  const [autoPicked, setAutoPicked] = useState(false);
  const list = useQuery({
    queryKey: ["sim-orders", refreshKey],
    queryFn: () => apiGet<{ items?: OrderRow[] } | OrderRow[]>("/sim/orders"),
  });
  const detail = useQuery({
    queryKey: ["sim-order", id],
    queryFn: () => apiGet<Record<string, unknown>>(`/sim/orders/${id}`),
    enabled: !!id,
  });
  const fillsQ = useQuery({
    queryKey: ["sim-order-fills", id],
    queryFn: () => fetchAllOrderFills(id!),
    enabled: !!id,
  });
  const raw = list.data?.body.data;
  const rows: OrderRow[] = Array.isArray(raw)
    ? raw
    : (raw as { items?: OrderRow[] })?.items || [];

  useEffect(() => {
    if (autoPicked || !rows.length) return;
    let best: OrderRow | null = null;
    for (const r of rows) {
      const oid = Number(r.order_id);
      if (!Number.isFinite(oid)) continue;
      if (!best || oid > Number(best.order_id)) best = r;
    }
    if (best?.order_id != null) {
      setId(String(best.order_id));
      setAutoPicked(true);
    }
  }, [rows, autoPicked]);

  const d = detail.data?.body.data;
  const fills = fillsQ.data || [];
  const tcaRaw = (d?.tca as (TcaBlob & Record<string, unknown>) | null) || null;
  const pretradeRaw = (d?.pretrade as Record<string, unknown> | null) || null;
  const colors = useMemo(() => cssChartColors(), []);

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

  const quickRead = (d?.quick_read as { vi?: string; en?: string } | undefined) || null;

  const summary = useMemo(() => {
    const n = rows.length;
    const isVals = rows.map((r) => tcaIsBps(r.tca)).filter((v): v is number => v != null);
    const avgIs = isVals.length ? isVals.reduce((a, b) => a + b, 0) / isVals.length : null;
    let bandLo: number | null = null;
    let bandHi: number | null = null;
    let refusedNum = 0;
    let refusedDen = 0;
    for (const r of rows) {
      const band = resolveForecastBps(r.pretrade || {}, r.tca || {});
      if (band) {
        bandLo = bandLo == null ? band[0] : Math.min(bandLo, band[0]);
        bandHi = bandHi == null ? band[1] : Math.max(bandHi, band[1]);
      }
      const filled = Number(r.filled_qty ?? 0);
      const refused = Number(tcaRefusedQty(r.tca) ?? 0);
      refusedNum += refused;
      refusedDen += filled + refused;
    }
    const refusedShare = refusedDen > 0 ? refusedNum / refusedDen : null;
    return { n, avgIs, bandLo, bandHi, refusedShare };
  }, [rows]);

  const isChartOpt = useMemo(() => {
    const sorted = [...rows].sort((a, b) => Number(a.order_id) - Number(b.order_id));
    const xs = sorted.map((r) => String(r.order_id ?? ""));
    const isPts = sorted.map((r) => tcaIsBps(r.tca));
    const loPts = sorted.map((r) => {
      const b = resolveForecastBps(r.pretrade || {}, r.tca || {});
      return b ? b[0] : null;
    });
    const hiPts = sorted.map((r) => {
      const b = resolveForecastBps(r.pretrade || {}, r.tca || {});
      return b ? b[1] : null;
    });
    const y = isChartYRange(isPts, loPts, hiPts);
    const isName = t(lang, "blotter.isRealized");
    const bandName = t(lang, "blotter.forecastBand");
    // Per-order vertical range: [categoryIndex, high, low]
    const bandData = xs.map((_, i) => {
      const hi = hiPts[i];
      const lo = loPts[i];
      if (hi == null || lo == null) return null;
      return [i, hi, lo] as [number, number, number];
    }).filter(Boolean) as [number, number, number][];
    return {
      backgroundColor: "transparent",
      animation: false,
      grid: { left: 48, right: 12, top: 28, bottom: 32, containLabel: false },
      tooltip: {
        ...monoTooltip(colors),
        trigger: "axis" as const,
        axisPointer: { type: "shadow" as const },
      },
      legend: {
        data: [isName, bandName],
        textStyle: { color: colors.text, fontSize: 10 },
      },
      xAxis: {
        type: "category" as const,
        data: xs,
        name: t(lang, "col.orderId"),
        axisLabel: { color: colors.muted, fontSize: 10 },
      },
      yAxis: {
        type: "value" as const,
        name: "bps",
        min: y.min,
        max: y.max,
        interval: y.interval,
        scale: false,
        axisLabel: {
          color: colors.muted,
          fontSize: 10,
          formatter: (v: number) => formatBpsTick(v),
        },
        splitLine: { lineStyle: { color: colors.grid } },
      },
      series: [
        {
          name: bandName,
          type: "custom" as const,
          renderItem: (
            _params: unknown,
            api: {
              value: (dim: number) => number;
              coord: (v: [number, number]) => [number, number];
              style: () => Record<string, unknown>;
            },
          ) => {
            const idx = api.value(0);
            const high = api.coord([idx, api.value(1)]);
            const low = api.coord([idx, api.value(2)]);
            const half = 5;
            const stroke = colors.muted;
            return {
              type: "group",
              children: [
                {
                  type: "line",
                  shape: { x1: high[0], y1: high[1], x2: low[0], y2: low[1] },
                  style: { stroke, lineWidth: 1.5 },
                },
                {
                  type: "line",
                  shape: {
                    x1: high[0] - half,
                    y1: high[1],
                    x2: high[0] + half,
                    y2: high[1],
                  },
                  style: { stroke, lineWidth: 1.5 },
                },
                {
                  type: "line",
                  shape: {
                    x1: low[0] - half,
                    y1: low[1],
                    x2: low[0] + half,
                    y2: low[1],
                  },
                  style: { stroke, lineWidth: 1.5 },
                },
              ],
            };
          },
          encode: { x: 0, y: [1, 2] },
          data: bandData,
          z: 2,
          clip: true,
        },
        {
          name: isName,
          type: "scatter" as const,
          data: isPts,
          symbolSize: 9,
          itemStyle: { color: colors.accent },
          z: 5,
          clip: true,
        },
      ],
    };
  }, [rows, colors, lang]);

  const gridH = Math.min(24 + 22 * Math.max(rows.length, 1) + 4, 160);

  return (
    <div className="uc-panel-stack" data-testid="blotter-panel">
      <PanelTitleStrip
        lang={lang}
        title={t(lang, "blotter.title")}
        descKey="panel.desc.blotter"
        quality={list.data?.body.quality}
        runId={list.data?.body.run_id}
        configHash={list.data?.body.engine_config_hash}
      />
      {list.isLoading ? <PanelState lang={lang} kind="loading" /> : null}

      {/* 1 — order grid (auto-height, capped) */}
      <div
        className="ag-theme-uc"
        data-uc-section="blotter-grid"
        style={{ flex: "0 0 auto", height: gridH, overflow: "hidden" }}
        data-testid="blotter-grid"
      >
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

      {/* 2 — summary + IS chart side by side ≤ 260px */}
      <div
        data-uc-section="blotter-summary-is"
        style={{
          display: "flex",
          gap: 8,
          flex: "0 0 auto",
          height: 260,
          maxHeight: 260,
          minHeight: 220,
          overflow: "hidden",
          borderTop: "1px solid var(--grid)",
          borderBottom: "1px solid var(--grid)",
        }}
      >
        <div
          data-testid="blotter-summary"
          style={{
            flex: "0 0 240px",
            padding: "8px 10px",
            fontFamily: "var(--font-mono)",
            fontSize: 12,
            display: "flex",
            flexDirection: "column",
            gap: 8,
            overflow: "hidden",
            borderRight: "1px solid var(--grid)",
          }}
        >
          <strong style={{ fontFamily: "var(--font-ui)" }}>{t(lang, "blotter.summary")}</strong>
          <span>
            {t(lang, "blotter.ordersN")}: {summary.n}
          </span>
          <span>
            {t(lang, "blotter.avgIs")}:{" "}
            {summary.avgIs == null ? "—" : formatBps(summary.avgIs)}
          </span>
          <span>
            {t(lang, "blotter.forecastBand")}:{" "}
            {summary.bandLo == null || summary.bandHi == null
              ? "—"
              : `${formatBps(summary.bandLo)} … ${formatBps(summary.bandHi)}`}
          </span>
          <span>
            {t(lang, "blotter.refusedShare")}:{" "}
            {summary.refusedShare == null
              ? "—"
              : `${(summary.refusedShare * 100).toFixed(1)}%`}
          </span>
        </div>
        <div
          className="uc-chart-host"
          data-testid="blotter-is-chart"
          style={{ flex: 1, minWidth: 0, minHeight: 0, height: "100%", overflow: "hidden" }}
        >
          <ChartFrame
            lang={lang}
            title={t(lang, "blotter.isVsForecast")}
            option={isChartOpt}
            fill
            exportName="blotter-is-forecast"
          />
        </div>
      </div>

      {/* 3 — OrderDetail fills remaining; fills chart ≥ 300px */}
      {id && fillsQ.isLoading ? <PanelState lang={lang} kind="loading" /> : null}
      {id && !fillsQ.isLoading ? (
        <div
          className="uc-panel-grow"
          data-uc-section="blotter-order-detail"
          style={{
            flex: "1 0 300px",
            minHeight: 300,
            overflow: "hidden",
            display: "flex",
            flexDirection: "column",
          }}
        >
          <OrderDetail
            lang={lang}
            fills={fills}
            tca={tcaRaw}
            pretrade={pretradeRaw}
            quickRead={quickRead}
          />
        </div>
      ) : null}
    </div>
  );
}
