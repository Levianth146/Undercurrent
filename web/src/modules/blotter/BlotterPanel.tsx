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
import { formatPct } from "../../format/pct";
import { formatPrice } from "../../format/price";
import { formatQty } from "../../format/qty";
import { OrderDetail } from "./OrderDetail";
import { fetchAllOrderFills } from "./fetchOrderFills";
import { buildGridTheme, gridDefaultColDef } from "../../theme/agGridTheme";
import {
  categoryAxisLabel,
  chartGrid,
  chartLegend,
  useChartColors,
  monoTooltip,
  valueAxis,
} from "../../charts/ucChart";
import { resolveForecastBps } from "./orderDetailModel";
import { isChartYRange } from "./isChartYRange";
import { whenLoaded } from "../../format/pending";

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
  notes?: string | null;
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

type OrderState = "PENDING" | "PARTIAL" | "FILLED" | "CANCELLED" | "REJECTED";

function orderState(r: OrderRow | undefined): OrderState {
  const st = String(r?.status || "").toUpperCase();
  if (st === "CANCELLED" || st === "REJECTED" || st === "FILLED") return st;
  const filled = Number(r?.filled_qty ?? 0);
  return filled > 0 ? "PARTIAL" : "PENDING";
}

export function BlotterPanel({
  lang,
  refreshKey,
  focusOrderId,
  onSelectOrder,
}: {
  lang: Lang;
  refreshKey: number;
  focusOrderId?: string | null;
  onSelectOrder?: (orderId: string) => void;
}) {
  const theme = useMemo(() => buildGridTheme("quartz"), []);
  const [id, setId] = useState<string | null>(focusOrderId ?? null);
  const [autoPicked, setAutoPicked] = useState(!!focusOrderId);

  useEffect(() => {
    if (focusOrderId) {
      setId(focusOrderId);
      setAutoPicked(true);
    }
  }, [focusOrderId]);
  const [narrow, setNarrow] = useState(
    () => (typeof window !== "undefined" ? window.innerWidth < 1400 : false),
  );
  useEffect(() => {
    const onResize = () => setNarrow(window.innerWidth < 1400);
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);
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
    // Prefer a FILLED order for TCA detail; skip CANCELLED.
    let best: OrderRow | null = null;
    for (const r of rows) {
      const oid = Number(r.order_id);
      if (!Number.isFinite(oid)) continue;
      const st = String(r.status || "").toUpperCase();
      if (st === "CANCELLED") continue;
      const filled = st === "FILLED";
      if (!best) {
        best = r;
        continue;
      }
      const bestFilled = String(best.status || "").toUpperCase() === "FILLED";
      if (filled && !bestFilled) {
        best = r;
        continue;
      }
      if (filled === bestFilled && oid > Number(best.order_id)) best = r;
    }
    if (best?.order_id != null) {
      const oid = String(best.order_id);
      setId(oid);
      setAutoPicked(true);
    }
  }, [rows, autoPicked]);

  const d = detail.data?.body.data;
  const fills = fillsQ.data || [];
  const tcaRaw = (d?.tca as (TcaBlob & Record<string, unknown>) | null) || null;
  const pretradeRaw = (d?.pretrade as Record<string, unknown> | null) || null;
  const colors = useChartColors();

  const cols = useMemo<ColDef<OrderRow>[]>(
    () => {
      const tip = (shortKey: string, fullKey: string) => {
        const full = t(lang, fullKey);
        return full !== fullKey ? full : t(lang, shortKey);
      };
      const out: ColDef<OrderRow>[] = [
      { field: "order_id", headerName: "#", width: 56, minWidth: 52, cellClass: "uc-num", headerTooltip: t(lang, "col.orderId") },
      { field: "symbol", headerName: t(lang, "col.symbol"), width: 72, minWidth: 64 },
      {
        field: "side",
        headerName: t(lang, "col.side"),
        width: 64,
        minWidth: 56,
        valueFormatter: (p) => {
          const u = String(p.value || "").toUpperCase();
          const key = `order.side.${u}`;
          const lab = t(lang, key);
          return lab !== key ? lab : u || "—";
        },
      },
      {
        field: "status",
        headerName: t(lang, "col.status"),
        width: 110,
        minWidth: 96,
        valueGetter: (p) => orderState(p.data),
        valueFormatter: (p) => t(lang, `order.state.${String(p.value)}`),
      },
      {
        field: "gate_overall",
        headerName: t(lang, "col.gate"),
        width: 80,
        minWidth: 72,
        valueFormatter: (p) => severityLabel(lang, p.value as string),
      },
      {
        field: "notes",
        headerName: lang === "en" ? "Notes" : "Ghi chú",
        flex: 1,
        minWidth: 100,
        valueGetter: (p) => {
          const raw = p.data?.notes ? String(p.data.notes) : "";
          const key = raw ? `order.note.${raw}` : "";
          const notes =
            raw && t(lang, key) !== key ? t(lang, key) : raw;
          if (!narrow) return notes || "—";
          const refused = tcaRefusedQty(p.data?.tca);
          if (refused != null && refused > 0) {
            const tag =
              lang === "en"
                ? `phantom liquidity ${formatQty(refused, lang)} sh`
                : `thanh khoản ảo ${formatQty(refused, lang)} cp`;
            return notes ? `${notes}; ${tag}` : tag;
          }
          return notes || "—";
        },
      },
      {
        field: "qty",
        headerName: t(lang, "col.qty"),
        width: 96,
        minWidth: 88,
        type: "rightAligned",
        cellClass: "uc-num",
        valueFormatter: (p) => formatQty(p.value as number | null | undefined, lang),
      },
      {
        field: "filled_qty",
        headerName: t(lang, "col.filled"),
        headerTooltip: tip("col.filled", "col.filled.full"),
        width: 96,
        minWidth: 88,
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
        headerTooltip: tip("col.avgPx", "col.avgPx.full"),
        width: 100,
        minWidth: 92,
        type: "rightAligned",
        cellClass: "uc-num",
        valueFormatter: (p) => formatPrice(p.value as string | number | null | undefined, lang),
      },
      {
        colId: "is_bps",
        headerName: t(lang, "col.isBps"),
        headerTooltip: tip("col.isBps", "col.isBps.full"),
        width: 72,
        minWidth: 64,
        type: "rightAligned",
        cellClass: "uc-num",
        valueGetter: (p) => tcaIsBps(p.data?.tca),
        valueFormatter: (p) => formatBps(p.value as number | null | undefined, lang),
      },
      {
        colId: "fee_bps",
        headerName: t(lang, "col.feeBps"),
        headerTooltip: tip("col.feeBps", "col.feeBps.full"),
        width: 72,
        minWidth: 64,
        type: "rightAligned",
        cellClass: "uc-num",
        valueGetter: (p) => tcaFeeBps(p.data?.tca),
        valueFormatter: (p) => formatBps(p.value as number | null | undefined, lang),
      },
      {
        colId: "refused_qty",
        headerName: t(lang, "col.refusedQty"),
        headerTooltip: tip("col.refusedQty", "col.refusedQty.full"),
        width: 88,
        minWidth: 80,
        type: "rightAligned",
        cellClass: "uc-num",
        valueGetter: (p) => tcaRefusedQty(p.data?.tca),
        valueFormatter: (p) => formatQty(p.value as number | null | undefined, lang),
      },
    ];
      if (narrow) {
        // Below 1400: keep id/symbol/side/qty/filled/IS; merge notes into detail panel
        return out.filter(
          (c) =>
            c.colId !== "fee_bps" &&
            c.colId !== "refused_qty" &&
            c.field !== "gate_overall" &&
            c.field !== "notes" &&
            c.field !== "avg_px",
        );
      }
      return out;
    },
    [lang, narrow],
  );

  const quickRead = (d?.quick_read as { vi?: string; en?: string } | undefined) || null;

  const summary = useMemo(() => {
    // Filled-qty-weighted IS over FILLED orders only; n = count of those.
    let wSum = 0;
    let wIs = 0;
    let nFilled = 0;
    let refusedNum = 0;
    let refusedDen = 0;
    for (const r of rows) {
      const st = String(r.status || "").toUpperCase();
      const filled = Number(r.filled_qty ?? 0);
      const refused = Number(tcaRefusedQty(r.tca) ?? 0);
      refusedNum += refused;
      refusedDen += filled + refused;
      if (st !== "FILLED") continue;
      const isv = tcaIsBps(r.tca);
      if (isv == null || !(filled > 0)) continue;
      nFilled += 1;
      wSum += filled;
      wIs += isv * filled;
    }
    const avgIs = wSum > 0 ? wIs / wSum : null;
    const refusedShare = refusedDen > 0 ? refusedNum / refusedDen : null;
    return { n: nFilled, avgIs, refusedShare };
  }, [rows]);

  const orderBand = useMemo(() => {
    if (!id) return { bandLo: null as number | null, bandHi: null as number | null };
    const row = rows.find((r) => String(r.order_id) === id);
    if (!row) return { bandLo: null, bandHi: null };
    const band = resolveForecastBps(row.pretrade || {}, row.tca || {});
    return band
      ? { bandLo: band[0], bandHi: band[1] }
      : { bandLo: null, bandHi: null };
  }, [id, rows]);

  const isChartOpt = useMemo(() => {
    // Exclude CANCELLED from the IS chart.
    const sorted = [...rows]
      .filter((r) => String(r.status || "").toUpperCase() !== "CANCELLED")
      .sort((a, b) => Number(a.order_id) - Number(b.order_id));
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
      grid: chartGrid(),
      tooltip: {
        ...monoTooltip(colors, lang, {
          [isName]: "bps",
          [bandName]: "bps",
        }),
        trigger: "axis" as const,
        axisPointer: { type: "shadow" as const },
      },
      legend: chartLegend(colors, [isName, bandName]),
      xAxis: {
        type: "category" as const,
        data: xs,
        axisLabel: categoryAxisLabel(colors),
      },
      yAxis: valueAxis(colors, lang, "bps", {
        min: y.min,
        max: y.max,
        interval: y.interval,
        scale: false,
        splitLine: { lineStyle: { color: colors.grid } },
      }),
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

  const gridCapRows = 10;
  const gridCapH = 24 + 22 * gridCapRows + 4;
  const gridAuto = rows.length <= gridCapRows;

  return (
    <div className="uc-panel-stack" data-testid="blotter-panel">
      <PanelTitleStrip
        lang={lang}
        title={t(lang, "blotter.title")}
        descKey="panel.desc.blotter"
        quality={list.data?.body.quality}
        runId={list.data?.body.run_id}
        configHash={list.data?.body.engine_config_hash}
        pending={list.isLoading}
      />
      <p className="uc-sim-note" data-testid="sim-default-note">
        {t(lang, "portfolio.simNote").replace("{code}", "sim_default")}
      </p>
      {list.isLoading ? <PanelState lang={lang} kind="loading" /> : null}

      {/* 1 — orders grid + summary (row); grid autoHeight capped ~10 rows */}
      <div
        data-uc-section="blotter-grid-summary"
        style={{
          display: "flex",
          flexDirection: "row",
          alignItems: "flex-start",
          gap: 8,
          flex: "0 0 auto",
          width: "100%",
          borderBottom: "1px solid var(--grid)",
        }}
      >
        <div
          className="ag-theme-uc"
          style={{
            flex: "1 1 auto",
            minWidth: 0,
            maxHeight: gridCapH,
            height: gridAuto ? undefined : gridCapH,
            overflow: gridAuto ? "visible" : "auto",
          }}
          data-testid="blotter-grid"
        >
          <AgGridReact<OrderRow>
            theme={theme}
            rowData={rows}
            loading={list.isLoading}
            columnDefs={cols}
            defaultColDef={gridDefaultColDef}
            key={lang} // AG Grid reads localeText only at creation
            localeText={gridLocaleText(lang)}
            domLayout={gridAuto ? "autoHeight" : "normal"}
            suppressHorizontalScroll
            onGridSizeChanged={(e) => {
              try {
                e.api.sizeColumnsToFit({
                  defaultMinWidth: 64,
                  columnLimits: e.api.getColumns()?.map((c) => ({
                    key: c.getColId(),
                    minWidth: Math.max(c.getMinWidth() ?? 64, 64),
                  })),
                });
              } catch {
                /* grid not ready */
              }
            }}
            onFirstDataRendered={(e) => {
              try {
                e.api.sizeColumnsToFit({
                  defaultMinWidth: 64,
                  columnLimits: e.api.getColumns()?.map((c) => ({
                    key: c.getColId(),
                    minWidth: Math.max(c.getMinWidth() ?? 64, 64),
                  })),
                });
              } catch {
                /* grid not ready */
              }
            }}
            onRowClicked={(e) => {
              const oid = String(e.data?.order_id ?? "");
              if (!oid) return;
              setId(oid);
              onSelectOrder?.(oid);
            }}
          />
        </div>
        <div
          data-testid="blotter-summary"
          style={{
            flex: "0 0 220px",
            padding: "8px 10px",
            fontFamily: "var(--font-num)",
            fontSize: 12,
            display: "flex",
            flexDirection: "column",
            gap: 8,
            overflow: "hidden",
            borderLeft: "1px solid var(--grid)",
            alignSelf: "stretch",
          }}
        >
          <strong style={{ fontFamily: "var(--font-ui)" }}>{t(lang, "blotter.summary")}</strong>
          <span>
            {t(lang, "blotter.ordersN")}: {whenLoaded(lang, list.isLoading, String(summary.n))}
          </span>
          <span>
            {t(lang, "blotter.avgIs")}:{" "}
            {whenLoaded(
              lang,
              list.isLoading,
              summary.avgIs == null ? "—" : formatBps(summary.avgIs, lang),
            )}
          </span>
          <span data-testid="blotter-summary-band">
            {id
              ? t(lang, "blotter.forecastBandOrder").replace("{id}", id)
              : t(lang, "blotter.forecastBand")}
            :{" "}
            {whenLoaded(
              lang,
              list.isLoading || detail.isLoading,
              orderBand.bandLo == null || orderBand.bandHi == null
                ? "—"
                : `${formatBps(orderBand.bandLo, lang)} … ${formatBps(orderBand.bandHi, lang)}`,
            )}
          </span>
          <span>
            {t(lang, "blotter.refusedShare")}:{" "}
            {whenLoaded(
              lang,
              list.isLoading,
              summary.refusedShare == null
                ? "—"
                : formatPct(summary.refusedShare, lang, { asFraction: true, digits: 1 }),
            )}
          </span>
        </div>
      </div>

      {/* 2 — IS chart */}
      <div
        className="uc-chart-host"
        data-uc-section="blotter-summary-is"
        data-testid="blotter-is-chart"
        style={{
          flex: "0 0 auto",
          height: 260,
          maxHeight: 260,
          minHeight: 260,
          width: "100%",
          overflow: "hidden",
          borderBottom: "1px solid var(--grid)",
        }}
      >
        <ChartFrame
          lang={lang}
          title={t(lang, "blotter.isVsForecast")}
          option={isChartOpt}
          loading={list.isLoading}
          fill
          exportName="blotter-is-forecast"
        />
      </div>

      {/* 3 — OrderDetail fills remaining; fills chart ≥ 300px */}
      {id && (fillsQ.isLoading || detail.isLoading) ? (
        <PanelState lang={lang} kind="loading" />
      ) : null}
      {id && !fillsQ.isLoading && !detail.isLoading ? (
        <div
          data-uc-section="blotter-order-detail"
          data-testid="blotter-order-detail"
          style={{
            flex: "0 0 auto",
            minHeight: 320,
            overflow: "visible",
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
