import { useMemo } from "react";
import ReactECharts from "echarts-for-react";
import { t } from "../../i18n";
import type { Lang } from "../../state/prefs";
import { formatClock } from "../../format/time";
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
  const clocks = model.fills.map((f) => formatClock(f.ts));
  const fillQty = model.fills.map((f) => f.qty || 0);
  const fillPx = model.fills.map((f) => {
    const n = typeof f.px === "number" ? f.px : Number(f.px);
    return Number.isFinite(n) ? n : null;
  });

  return (
    <div style={{ padding: 8 }} data-testid="order-detail">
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
      <strong>{t(lang, "blotter.fills")}</strong>
      <ReactECharts
        style={{ height: 220 }}
        option={{
          backgroundColor: "transparent",
          grid: { left: 48, right: 56, top: 28, bottom: 28 },
          tooltip: { trigger: "axis" },
          legend: {
            data: [
              t(lang, "blotter.fill"),
              t(lang, "blotter.cumQty"),
              t(lang, "blotter.fillPx"),
            ],
            textStyle: { color: "var(--muted)", fontSize: 11 },
          },
          xAxis: {
            type: "category",
            data: clocks,
            axisLabel: { color: "var(--muted)", fontSize: 10 },
          },
          yAxis: [
            {
              type: "value",
              name: t(lang, "col.qty"),
              axisLabel: { color: "var(--muted)", fontSize: 10 },
              splitLine: { lineStyle: { color: "var(--grid)" } },
            },
            {
              type: "value",
              name: t(lang, "col.avgPx"),
              axisLabel: { color: "var(--muted)", fontSize: 10 },
              splitLine: { show: false },
            },
          ],
          series: [
            {
              name: t(lang, "blotter.fill"),
              type: "bar",
              yAxisIndex: 0,
              data: fillQty,
              itemStyle: { color: "var(--accent)" },
              barWidth: 4,
            },
            {
              name: t(lang, "blotter.cumQty"),
              type: "line",
              yAxisIndex: 0,
              showSymbol: false,
              data: model.cum_qty,
              lineStyle: { width: 1.5, color: "var(--up)" },
            },
            {
              name: t(lang, "blotter.fillPx"),
              type: "line",
              yAxisIndex: 1,
              showSymbol: false,
              data: fillPx,
              lineStyle: { width: 1, color: "var(--muted)" },
              markLine:
                model.arrival_px != null || model.avg_px != null
                  ? {
                      symbol: "none",
                      label: { fontSize: 10, color: "var(--muted)" },
                      data: [
                        ...(model.arrival_px != null
                          ? [
                              {
                                yAxis: model.arrival_px,
                                name: t(lang, "blotter.arrivalPx"),
                                lineStyle: { type: "dashed", color: "var(--warn)" },
                                label: {
                                  formatter: () =>
                                    `${t(lang, "blotter.arrivalPx")} ${formatPrice(model.arrival_px, lang)}`,
                                },
                              },
                            ]
                          : []),
                        ...(model.avg_px != null
                          ? [
                              {
                                yAxis: model.avg_px,
                                name: t(lang, "blotter.avgPx"),
                                lineStyle: { type: "solid", color: "var(--up)" },
                                label: {
                                  formatter: () =>
                                    `${t(lang, "blotter.avgPx")} ${formatPrice(model.avg_px, lang)}`,
                                },
                              },
                            ]
                          : []),
                      ],
                    }
                  : undefined,
            },
          ],
        }}
      />
      <div style={{ fontFamily: "var(--font-mono)", fontSize: 11, marginTop: 4 }}>
        Σ qty {formatQty(model.cum_qty[model.cum_qty.length - 1] ?? 0, lang)}
      </div>
    </div>
  );
}
