import { useQuery } from "@tanstack/react-query";
import ReactECharts from "echarts-for-react";
import { apiGet } from "../../api/client";
import { t } from "../../i18n";
import type { Lang } from "../../state/prefs";
import { formatPrice } from "../../format/price";

type Chip = {
  symbol?: string;
  last?: number | string | null;
  change_pct?: number | string | null;
  spark?: number[];
  note?: string;
};

type Breadth = {
  advances?: number | null;
  declines?: number | null;
  unchanged?: number | null;
};

function Spark({ values, up }: { values: number[]; up: boolean }) {
  if (!values.length) {
    return <div style={{ height: 28, color: "var(--muted)", fontSize: 10 }}>—</div>;
  }
  return (
    <ReactECharts
      style={{ height: 28, width: 96 }}
      opts={{ renderer: "canvas" }}
      option={{
        animation: false,
        grid: { left: 0, right: 0, top: 2, bottom: 2 },
        xAxis: { type: "category", show: false, data: values.map((_, i) => i) },
        yAxis: { type: "value", show: false, scale: true },
        series: [
          {
            type: "line",
            data: values,
            showSymbol: false,
            lineStyle: { width: 1, color: up ? "var(--up)" : "var(--down)" },
          },
        ],
      }}
    />
  );
}

export function MarketStrip({
  lang,
  date,
  slot,
  refreshKey,
}: {
  lang: Lang;
  date: string;
  slot: string;
  refreshKey: number;
}) {
  const q = useQuery({
    queryKey: ["market", date, slot, refreshKey],
    queryFn: () =>
      apiGet<{ chips?: Chip[]; breadth?: Breadth }>(
        `/market/${date}?at=${encodeURIComponent(slot)}`,
      ),
  });
  const chips = q.data?.body.data?.chips || [];
  const breadth = q.data?.body.data?.breadth || {};
  return (
    <div className="uc-market-strip" data-testid="market-strip">
      {chips.map((c) => {
        const chg = c.change_pct == null ? null : Number(c.change_pct);
        const up = chg == null ? true : chg >= 0;
        const isBasis = c.symbol === "VN30F1M";
        return (
          <div key={c.symbol || "chip"} className="uc-market-chip">
            <span className="uc-sym">
              {isBasis ? `${c.symbol} · ${t(lang, "market.basis")}` : c.symbol}
            </span>
            <span className="uc-last">
              {isBasis && c.note === "NO_DATA"
                ? t(lang, "state.noData")
                : formatPrice(c.last, lang)}
            </span>
            <span className={`uc-chg ${up ? "up" : "down"}`}>
              {chg == null || isBasis ? "—" : `${chg >= 0 ? "+" : ""}${chg.toFixed(2)}%`}
            </span>
            <Spark values={c.spark || []} up={up} />
          </div>
        );
      })}
      <div className="uc-market-chip">
        <span className="uc-sym">{t(lang, "market.breadth")}</span>
        <span className="uc-last">
          <span style={{ color: "var(--up)" }}>{breadth.advances ?? "—"}</span>
          {" / "}
          <span style={{ color: "var(--down)" }}>{breadth.declines ?? "—"}</span>
        </span>
        <span className="uc-chg" style={{ color: "var(--muted)" }}>
          {t(lang, "market.unchanged")}: {breadth.unchanged ?? "—"}
        </span>
      </div>
    </div>
  );
}
