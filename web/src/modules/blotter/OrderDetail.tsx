import { useMemo } from "react";
import { connect } from "echarts";
import { t } from "../../i18n";
import type { Lang } from "../../state/prefs";
import { formatBps } from "../../format/bps";
import { formatQty } from "../../format/qty";
import { formatVnd } from "../../format/vnd";
import { formatPrice } from "../../format/price";
import { QuickRead } from "../../components/QuickRead";
import { ChartFrame } from "../../components/ChartFrame";
import {
  bareSeriesName,
  categoryAxisLabel,
  chartGrid,
  chartLegend,
  cssChartColors,
  formatGmt7Hm,
  monoTooltip,
  timeDataZoom,
  valueAxis,
} from "../../charts/ucChart";
import {
  buildOrderDetailModel,
  type FillRow,
  type PretradeBlob,
  type TcaBlob,
} from "./orderDetailModel";

connect("blotter-module");

export function OrderDetail({
  lang,
  fills,
  tca,
  pretrade,
  quickRead,
}: {
  lang: Lang;
  fills: FillRow[];
  tca?: TcaBlob;
  pretrade?: PretradeBlob;
  quickRead?: { vi?: string; en?: string } | null;
}) {
  const model = useMemo(
    () => buildOrderDetailModel(fills, tca, pretrade),
    [fills, tca, pretrade],
  );
  const forecast = model.forecast_bps;
  const legendFill = t(lang, "blotter.fills");
  const legendCum = t(lang, "blotter.cumQty");
  const legendPx = bareSeriesName(t(lang, "blotter.fillsPx"));
  const legendArrival = bareSeriesName(t(lang, "blotter.arrivalPx"));
  const legendArrivalFull =
    model.arrival_px != null
      ? `${legendArrival} ${formatPrice(model.arrival_px, lang)}`
      : legendArrival;
  const colors = useMemo(() => cssChartColors(), []);
  const lastCum = model.cum_qty_series[model.cum_qty_series.length - 1];
  const lastCumQty = lastCum?.[1] ?? model.cum_qty[model.cum_qty.length - 1] ?? 0;
  const lastCumTs = lastCum?.[0] ?? null;
  const fillsTitle = t(lang, "blotter.fillsTitle")
    .replace("{title}", legendFill)
    .replace("{n}", String(fills.length))
    .replace("{kl}", formatQty(lastCumQty, lang));

  const colorFill = colors.accent;
  const colorCum = colors.up;
  const colorPx = colors.muted;

  const option = useMemo(
    () => ({
      backgroundColor: "transparent",
      animation: false,
      color: [colorFill, colorCum, colorPx],
      grid: chartGrid({ right: 120 }),
      tooltip: monoTooltip(colors, lang, {
        [legendFill]: "volume",
        [legendCum]: "volume",
        [legendPx]: "price",
      }),
      dataZoom: timeDataZoom({ right: 120 }),
      legend: {
        ...chartLegend(colors),
        data: [
          { name: legendFill, itemStyle: { color: colorFill } },
          { name: legendCum, itemStyle: { color: colorCum } },
          { name: legendPx, itemStyle: { color: colorPx } },
          ...(model.arrival_px != null
            ? [{ name: legendArrivalFull, itemStyle: { color: colors.warn } }]
            : []),
        ],
        inactiveColor: colors.muted,
      },
      xAxis: {
        type: "time",
        min: "dataMin",
        max: "dataMax",
        axisLabel: {
          ...categoryAxisLabel(colors),
          formatter: (v: number) => formatGmt7Hm(v),
        },
      },
      yAxis: [
        valueAxis(colors, lang, "volume", {
          splitLine: { lineStyle: { color: colors.grid } },
        }),
        valueAxis(colors, lang, "price", {
          scale: true,
          splitLine: { show: false },
        }),
      ],
      series: [
        {
          name: legendFill,
          type: "bar",
          yAxisIndex: 0,
          data: model.fill_qty_series,
          color: colorFill,
          itemStyle: { color: colorFill },
          barMaxWidth: 4,
          large: false,
          clip: true,
        },
        {
          name: legendCum,
          type: "line",
          yAxisIndex: 0,
          showSymbol: false,
          data: model.cum_qty_series,
          color: colorCum,
          itemStyle: { color: colorCum },
          lineStyle: { width: 2, color: colorCum },
          clip: true,
          sampling: null,
        },
        {
          name: legendPx,
          type: "line",
          yAxisIndex: 1,
          showSymbol: false,
          data: model.fill_px_series,
          color: colorPx,
          itemStyle: { color: colorPx },
          lineStyle: { width: 1.5, color: colorPx },
          clip: true,
          sampling: null,
          // Dashed line only — arrival text lives in the legend ("Giá đến …")
          // so it never overlaps the price series.
          markLine:
            model.arrival_px != null
              ? {
                  symbol: "none",
                  silent: true,
                  animation: false,
                  label: { show: false },
                  lineStyle: { type: "dashed", width: 1.5, color: colors.warn },
                  data: [{ yAxis: model.arrival_px }],
                }
              : undefined,
        },
        // Invisible series so legend can toggle / display arrival text
        ...(model.arrival_px != null
          ? [
              {
                name: legendArrivalFull,
                type: "line" as const,
                yAxisIndex: 1,
                data: [],
                showSymbol: false,
                lineStyle: { type: "dashed" as const, width: 1.5, color: colors.warn },
                itemStyle: { color: colors.warn },
              },
            ]
          : []),
      ],
    }),
    [
      model,
      legendFill,
      legendCum,
      legendPx,
      legendArrivalFull,
      colors,
      colorFill,
      colorCum,
      colorPx,
      lang,
    ],
  );

  return (
    <div
      style={{
        padding: 8,
        display: "flex",
        flexDirection: "column",
        gap: 8,
        minHeight: 0,
        boxSizing: "border-box",
      }}
      data-testid="order-detail"
      data-fills-n={fills.length}
      data-cum-last={lastCumQty}
      data-cum-ts={lastCumTs ?? ""}
    >
      <div style={{ flex: "0 0 auto" }}>
        {/* Prefer API quick_read (localized open-loop caveat); fall back to bias.note */}
        {quickRead ? (
          <QuickRead lang={lang} payload={quickRead} />
        ) : (
          <div className="uc-quick-read" data-testid="quick-read">
            <strong>{t(lang, "quickRead.title")}</strong>
            <span className="uc-caveat">{t(lang, "bias.note")}</span>
          </div>
        )}
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "1fr 1fr 1fr",
            gap: 6,
            fontSize: 12,
            marginTop: 4,
          }}
        >
          <div>
            <div>{t(lang, "blotter.is")}</div>
            <div style={{ fontFamily: "var(--font-mono)" }}>{formatBps(model.is_bps)}</div>
          </div>
          <div>
            <div>{t(lang, "blotter.fee")}</div>
            <div style={{ fontFamily: "var(--font-mono)" }} data-testid="order-fee">
              {formatVnd(model.fee_vnd, lang)}
            </div>
          </div>
          <div>
            <div>{t(lang, "blotter.forecast")}</div>
            <div style={{ fontFamily: "var(--font-mono)" }} data-testid="order-forecast">
              {forecast ? `[${formatBps(forecast[0])}, ${formatBps(forecast[1])}]` : "—"}
            </div>
          </div>
          <div>
            <div>{t(lang, "blotter.refusedQty")}</div>
            <div style={{ fontFamily: "var(--font-mono)" }} data-testid="order-phantom-qty">
              {model.refused_qty != null && model.refused_qty > 0
                ? lang === "en"
                  ? `Phantom liquidity ${formatQty(model.refused_qty, lang)} sh`
                  : `Thanh khoản ảo ${formatQty(model.refused_qty, lang)} cp`
                : "—"}
            </div>
          </div>
          <div>
            <div>{t(lang, "blotter.refusedReason")}</div>
            <div>
              {model.refused_reason
                ? model.refused_reason === "PHANTOM_REFUSED" ||
                  String(model.refused_reason).toUpperCase().includes("PHANTOM")
                  ? t(lang, "alert.PHANTOM_REFUSED")
                  : String(model.refused_reason).replaceAll("_", " ")
                : "—"}
            </div>
          </div>
        </div>
      </div>
      {fills.length === 0 ? (
        <div
          data-testid="blotter-fills-pending"
          style={{
            marginTop: 8,
            padding: 10,
            borderLeft: "3px solid var(--accent)",
            fontFamily: "var(--font-ui)",
            fontSize: 12,
            color: "var(--text)",
          }}
        >
          {lang === "en"
            ? "No fills yet. On replay: fills when the decision session is re-run. Live: fills in-session."
            : "Chưa có khớp. Khi chạy lại phiên: lệnh sẽ khớp khi chạy lại phiên quyết định. Trong phiên: khớp trong phiên."}
        </div>
      ) : (
        <div
          className="uc-chart-host"
          data-testid="blotter-fills-chart"
          style={{ flex: "0 0 auto", height: 300, minHeight: 300, maxHeight: 300 }}
        >
          <ChartFrame
            key={`fills-${model.cum_qty_series.length}-${lastCumQty}`}
            lang={lang}
            title={fillsTitle}
            option={option}
            fill
            group="blotter-module"
            exportName="order-fills"
          />
        </div>
      )}
    </div>
  );
}
