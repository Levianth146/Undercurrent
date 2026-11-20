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
import { monoTooltip, timeDataZoom } from "../../charts/ucChart";
import {
  buildOrderDetailModel,
  type FillRow,
  type PretradeBlob,
  type TcaBlob,
} from "./orderDetailModel";

connect("blotter-module");

function cssVar(name: string, fallback: string): string {
  if (typeof window === "undefined") return fallback;
  const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return v || fallback;
}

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
  const legendPx = t(lang, "blotter.fillsPx");
  const legendArrival = t(lang, "blotter.arrivalPx");
  const colors = useMemo(
    () => ({
      text: cssVar("--text", "#1e2328"),
      muted: cssVar("--muted", "#5d6670"),
      accent: cssVar("--accent", "#1f5f99"),
      up: cssVar("--up", "#3fa66b"),
      down: cssVar("--down", "#d0524b"),
      warn: cssVar("--warn", "#c9a227"),
      grid: cssVar("--grid", "#c9ced4"),
    }),
    [],
  );
  const lastCum = model.cum_qty_series[model.cum_qty_series.length - 1];
  const lastCumQty = lastCum?.[1] ?? model.cum_qty[model.cum_qty.length - 1] ?? 0;
  const lastCumTs = lastCum?.[0] ?? null;

  const colorFill = colors.accent;
  const colorCum = colors.up;
  const colorPx = colors.muted;

  const option = useMemo(
    () => ({
      backgroundColor: "transparent",
      animation: false,
      color: [colorFill, colorCum, colorPx],
      grid: { left: 56, right: 64, top: 40, bottom: 52 },
      tooltip: monoTooltip(colors),
      dataZoom: timeDataZoom(),
      legend: {
        data: [
          { name: legendFill, itemStyle: { color: colorFill } },
          { name: legendCum, itemStyle: { color: colorCum } },
          { name: legendPx, itemStyle: { color: colorPx } },
        ],
        textStyle: { color: colors.text, fontSize: 12 },
        inactiveColor: colors.muted,
      },
      xAxis: {
        type: "time",
        min: "dataMin",
        max: "dataMax",
        axisLabel: {
          color: colors.muted,
          fontSize: 10,
          formatter: (v: number) => {
            const parts = new Intl.DateTimeFormat("en-GB", {
              timeZone: "Asia/Ho_Chi_Minh",
              hour: "2-digit",
              minute: "2-digit",
              hour12: false,
            }).formatToParts(new Date(v));
            const g = (ty: string) => parts.find((p) => p.type === ty)?.value ?? "";
            return `${g("hour")}:${g("minute")}`;
          },
        },
      },
      yAxis: [
        {
          type: "value",
          name: t(lang, "col.qty"),
          nameTextStyle: { color: colors.muted },
          axisLabel: { color: colors.muted, fontSize: 10 },
          splitLine: { lineStyle: { color: colors.grid } },
        },
        {
          type: "value",
          name: legendPx,
          nameTextStyle: { color: colors.muted },
          scale: true,
          axisLabel: { color: colors.muted, fontSize: 10 },
          splitLine: { show: false },
        },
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
          markLine:
            model.arrival_px != null
              ? {
                  symbol: "none",
                  silent: true,
                  animation: false,
                  label: {
                    show: true,
                    position: "insideStartTop",
                    distance: 6,
                    fontSize: 11,
                    color: colors.text,
                    formatter: `${legendArrival} ${formatPrice(model.arrival_px, lang)}`,
                  },
                  lineStyle: { type: "dashed", width: 1.5, color: colors.warn },
                  data: [{ yAxis: model.arrival_px, name: legendArrival }],
                }
              : undefined,
        },
      ],
    }),
    [
      model,
      legendFill,
      legendCum,
      legendPx,
      legendArrival,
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
        height: "100%",
        minHeight: 0,
        boxSizing: "border-box",
      }}
      data-testid="order-detail"
      data-fills-n={fills.length}
      data-cum-last={lastCumQty}
      data-cum-ts={lastCumTs ?? ""}
    >
      <div style={{ flex: "0 0 auto", overflow: "hidden" }}>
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
            <div style={{ fontFamily: "var(--font-mono)" }}>
              {formatQty(model.refused_qty, lang)}
            </div>
          </div>
          <div>
            <div>{t(lang, "blotter.refusedReason")}</div>
            <div>
              {model.refused_reason ? String(model.refused_reason).replaceAll("_", " ") : "—"}
            </div>
          </div>
          <div>
            <div>{t(lang, "blotter.realized")}</div>
            <div style={{ fontFamily: "var(--font-mono)" }}>{formatBps(model.realized_bps)}</div>
          </div>
        </div>
      </div>
      <div
        className="uc-chart-host"
        style={{ flex: "1 1 300px", minHeight: 300, overflow: "hidden" }}
      >
        <ChartFrame
          key={`fills-${model.cum_qty_series.length}-${lastCumQty}`}
          lang={lang}
          title={legendFill}
          option={option}
          fill
          group="blotter-module"
          exportName="order-fills"
        />
      </div>
      <div
        style={{ fontFamily: "var(--font-mono)", fontSize: 11, flex: "0 0 auto" }}
        data-testid="order-cum-qty"
      >
        Σ qty {formatQty(lastCumQty, lang)}
      </div>
    </div>
  );
}
