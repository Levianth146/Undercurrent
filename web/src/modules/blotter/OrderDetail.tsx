import { useMemo } from "react";
import ReactECharts from "echarts-for-react";
import { t } from "../../i18n";
import type { Lang } from "../../state/prefs";
import { formatBps } from "../../format/bps";
import { formatQty } from "../../format/qty";
import { formatVnd } from "../../format/vnd";
import { formatPrice } from "../../format/price";
import {
  buildOrderDetailModel,
  type FillRow,
  type PretradeBlob,
  type TcaBlob,
} from "./orderDetailModel";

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
}: {
  lang: Lang;
  fills: FillRow[];
  tca?: TcaBlob;
  pretrade?: PretradeBlob;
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
      warn: cssVar("--warn", "#c9a227"),
      grid: cssVar("--grid", "#c9ced4"),
    }),
    [],
  );
  const lastCum = model.cum_qty_series[model.cum_qty_series.length - 1];
  const lastCumQty = lastCum?.[1] ?? model.cum_qty[model.cum_qty.length - 1] ?? 0;
  const lastCumTs = lastCum?.[0] ?? null;

  const option = useMemo(
    () => ({
      backgroundColor: "transparent",
      animation: false,
      grid: { left: 52, right: 64, top: 36, bottom: 36 },
      tooltip: { trigger: "axis" },
      legend: {
        data: [legendFill, legendCum, legendPx],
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
          itemStyle: { color: colors.accent },
          barMaxWidth: 4,
          large: false,
          clip: false,
        },
        {
          name: legendCum,
          type: "line",
          yAxisIndex: 0,
          showSymbol: false,
          data: model.cum_qty_series,
          lineStyle: { width: 2, color: colors.up },
          clip: false,
          sampling: null,
        },
        {
          name: legendPx,
          type: "line",
          yAxisIndex: 1,
          showSymbol: false,
          data: model.fill_px_series,
          lineStyle: { width: 1.5, color: colors.accent },
          clip: false,
          sampling: null,
          markLine:
            model.arrival_px != null
              ? {
                  symbol: "none",
                  label: { fontSize: 10, color: colors.text },
                  data: [
                    {
                      yAxis: model.arrival_px,
                      name: legendArrival,
                      lineStyle: { type: "dashed", width: 1.5, color: colors.warn },
                      label: {
                        formatter: () =>
                          `${legendArrival} ${formatPrice(model.arrival_px, lang)}`,
                      },
                    },
                  ],
                }
              : undefined,
        },
      ],
    }),
    [model, legendFill, legendCum, legendPx, legendArrival, colors, lang],
  );

  return (
    <div
      style={{ padding: 8 }}
      data-testid="order-detail"
      data-fills-n={fills.length}
      data-cum-last={lastCumQty}
      data-cum-ts={lastCumTs ?? ""}
    >
      <div style={{ color: "var(--muted)", marginBottom: 6 }}>{t(lang, "bias.note")}</div>
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8, marginBottom: 8 }}>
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
          <div>{t(lang, "blotter.forecast")}</div>
          <div style={{ fontFamily: "var(--font-mono)" }} data-testid="order-forecast">
            {forecast ? `[${formatBps(forecast[0])}, ${formatBps(forecast[1])}]` : "—"}
          </div>
        </div>
        <div>
          <div>{t(lang, "blotter.realized")}</div>
          <div style={{ fontFamily: "var(--font-mono)" }}>{formatBps(model.realized_bps)}</div>
        </div>
      </div>
      <strong>{legendFill}</strong>
      <ReactECharts
        key={`fills-${model.cum_qty_series.length}-${lastCumQty}`}
        style={{ height: 240 }}
        notMerge
        lazyUpdate={false}
        option={option}
      />
      <div
        style={{ fontFamily: "var(--font-mono)", fontSize: 11, marginTop: 4 }}
        data-testid="order-cum-qty"
      >
        Σ qty {formatQty(lastCumQty, lang)}
      </div>
    </div>
  );
}
