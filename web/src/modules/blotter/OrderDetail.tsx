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
      <strong>{legendFill}</strong>
      <ReactECharts
        style={{ height: 240 }}
        option={{
          backgroundColor: "transparent",
          grid: { left: 52, right: 64, top: 32, bottom: 36 },
          tooltip: { trigger: "axis" },
          legend: {
            data: [legendFill, legendCum, legendPx],
            textStyle: { color: "var(--muted)", fontSize: 11 },
          },
          xAxis: {
            type: "time",
            axisLabel: {
              color: "var(--muted)",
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
              axisLabel: { color: "var(--muted)", fontSize: 10 },
              splitLine: { lineStyle: { color: "var(--grid)" } },
            },
            {
              type: "value",
              name: legendPx,
              scale: true,
              axisLabel: { color: "var(--muted)", fontSize: 10 },
              splitLine: { show: false },
            },
          ],
          series: [
            {
              name: legendFill,
              type: "bar",
              yAxisIndex: 0,
              data: model.fill_qty_series,
              itemStyle: { color: "var(--accent)" },
              barMaxWidth: 6,
            },
            {
              name: legendCum,
              type: "line",
              yAxisIndex: 0,
              showSymbol: false,
              data: model.cum_qty_series,
              lineStyle: { width: 1.5, color: "var(--up)" },
            },
            {
              name: legendPx,
              type: "line",
              yAxisIndex: 1,
              showSymbol: false,
              data: model.fill_px_series,
              lineStyle: { width: 1, color: "var(--muted)" },
              markLine:
                model.arrival_px != null
                  ? {
                      symbol: "none",
                      label: { fontSize: 10, color: "var(--muted)" },
                      data: [
                        {
                          yAxis: model.arrival_px,
                          name: legendArrival,
                          lineStyle: { type: "dashed", color: "var(--warn)" },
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
        }}
      />
      <div
        style={{ fontFamily: "var(--font-mono)", fontSize: 11, marginTop: 4 }}
        data-testid="order-cum-qty"
      >
        Σ qty {formatQty(model.cum_qty[model.cum_qty.length - 1] ?? 0, lang)}
      </div>
    </div>
  );
}
