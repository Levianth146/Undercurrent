import { useMemo } from "react";
import ReactECharts from "echarts-for-react";
import { t } from "../../i18n";
import type { Lang } from "../../state/prefs";
import { formatClock } from "../../format/time";
import { formatBps } from "../../format/bps";
import { formatQty } from "../../format/qty";
import { formatVnd } from "../../format/vnd";

type Fill = { ts?: string; qty?: number; px?: string | number; fee_vnd?: string | number };
type Tca = {
  is_bps?: number | null;
  fee_vnd?: string | number | null;
  refused_qty?: number | null;
  refused_reason?: string | null;
  forecast_bps?: [number, number] | null;
  realized_bps?: number | null;
};

export function OrderDetail({
  lang,
  fills,
  tca,
}: {
  lang: Lang;
  fills: Fill[];
  tca?: Tca | null;
}) {
  const cum = useMemo(() => {
    let s = 0;
    return fills.map((f) => {
      s += f.qty || 0;
      return s;
    });
  }, [fills]);

  const forecast = tca?.forecast_bps;
  const realized = tca?.realized_bps;

  return (
    <div style={{ padding: 8 }} data-testid="order-detail">
      <div style={{ color: "var(--muted)", marginBottom: 6 }}>{t(lang, "bias.note")}</div>
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8, marginBottom: 8 }}>
        <div>
          <div>{t(lang, "blotter.is")}</div>
          <div style={{ fontFamily: "var(--font-mono)" }}>{formatBps(tca?.is_bps)}</div>
        </div>
        <div>
          <div>{t(lang, "blotter.fee")}</div>
          <div style={{ fontFamily: "var(--font-mono)" }}>{formatVnd(tca?.fee_vnd, lang)}</div>
        </div>
        <div>
          <div>{t(lang, "blotter.refusedQty")}</div>
          <div style={{ fontFamily: "var(--font-mono)" }}>
            {formatQty(tca?.refused_qty, lang)}
          </div>
        </div>
        <div>
          <div>{t(lang, "blotter.refusedReason")}</div>
          <div>{tca?.refused_reason ? String(tca.refused_reason).replaceAll("_", " ") : "—"}</div>
        </div>
        <div>
          <div>{t(lang, "blotter.forecast")}</div>
          <div style={{ fontFamily: "var(--font-mono)" }}>
            {forecast
              ? `[${formatBps(forecast[0])}, ${formatBps(forecast[1])}]`
              : "—"}
          </div>
        </div>
        <div>
          <div>{t(lang, "blotter.realized")}</div>
          <div style={{ fontFamily: "var(--font-mono)" }}>{formatBps(realized)}</div>
        </div>
      </div>
      <strong>{t(lang, "blotter.fills")}</strong>
      <ReactECharts
        style={{ height: 200 }}
        option={{
          backgroundColor: "transparent",
          grid: { left: 40, right: 16, top: 24, bottom: 28 },
          tooltip: { trigger: "axis" },
          legend: { data: [t(lang, "blotter.fills"), t(lang, "blotter.forecast")], textStyle: { color: "var(--muted)", fontSize: 11 } },
          xAxis: {
            type: "category",
            data: fills.map((f) => formatClock(f.ts)),
            axisLabel: { color: "var(--muted)", fontSize: 10 },
          },
          yAxis: {
            type: "value",
            axisLabel: { color: "var(--muted)", fontSize: 10 },
            splitLine: { lineStyle: { color: "var(--grid)" } },
          },
          series: [
            {
              name: t(lang, "blotter.fills"),
              type: "bar",
              data: fills.map((f) => f.qty || 0),
              itemStyle: { color: "var(--accent)" },
              barWidth: 6,
            },
            {
              name: t(lang, "blotter.forecast"),
              type: "line",
              showSymbol: false,
              data: forecast
                ? cum.map(() => forecast[1])
                : [],
              lineStyle: { width: 1, type: "dashed", color: "var(--warn)" },
            },
            {
              name: t(lang, "blotter.realized"),
              type: "line",
              showSymbol: false,
              data: realized != null ? cum.map(() => realized) : [],
              lineStyle: { width: 1, color: "var(--up)" },
            },
          ],
        }}
      />
      <div style={{ fontFamily: "var(--font-mono)", fontSize: 11, marginTop: 4 }}>
        Σ qty {formatQty(cum[cum.length - 1] ?? 0, lang)}
      </div>
    </div>
  );
}
