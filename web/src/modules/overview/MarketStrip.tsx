import { useQuery } from "@tanstack/react-query";
import ReactECharts from "echarts-for-react";
import { apiGet } from "../../api/client";
import { t } from "../../i18n";
import type { Lang } from "../../state/prefs";
import { formatPrice } from "../../format/price";
import { formatVnd } from "../../format/vnd";
import { formatQty } from "../../format/qty";
import { formatPct } from "../../format/pct";
import { registerChart, useChartColors } from "../../charts/ucChart";
import { PanelState } from "../../components/PanelState";

type Chip = {
  symbol?: string;
  contract?: string | null;
  last?: number | string | null;
  change_pct?: number | string | null;
  spark?: number[];
  basis_pts?: number | string | null;
  note?: string | null;
};

type Breadth = {
  advances?: number | null;
  declines?: number | null;
  unchanged?: number | null;
};

type SessionTiles = {
  total_matched_vnd?: string | null;
  foreign_net_vnd?: string | null;
  vn30f_oi?: number | null;
  session_phase?: string | null;
  liquidity_vs_adv20?: number | null;
};

type Direction = "up" | "down" | "ref";

/** VN board convention: tăng / giảm / tham chiếu. Sign and ▲▼■ back up the colour. */
function direction(v: number | null): Direction {
  if (v == null || v === 0) return "ref";
  return v > 0 ? "up" : "down";
}

function Spark({ values, dir }: { values: number[]; dir: Direction }) {
  const colors = useChartColors();
  if (!values.length) {
    return <div style={{ height: 28, color: "var(--muted)", fontSize: 10 }}>—</div>;
  }
  return (
    <ReactECharts
      style={{ height: 28, width: "100%" }}
      opts={{ renderer: "canvas" }}
      onChartReady={registerChart}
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
            lineStyle: { width: 1, color: colors[dir] },
          },
        ],
      }}
    />
  );
}

function phaseLabel(lang: Lang, phase: string | null | undefined): string {
  if (!phase) return "—";
  const key = `market.phase.${phase}`;
  const v = t(lang, key);
  return v === key ? phase : v;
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
      apiGet<{ chips?: Chip[]; breadth?: Breadth; session_tiles?: SessionTiles }>(
        `/market/${date}?at=${encodeURIComponent(slot)}`,
      ),
  });
  const chips = q.data?.body.data?.chips || [];
  const breadth = q.data?.body.data?.breadth || {};
  const tiles = q.data?.body.data?.session_tiles || {};
  const foreignNet = tiles.foreign_net_vnd != null ? Number(tiles.foreign_net_vnd) : null;

  if (q.isLoading) {
    return (
      <div className="uc-market-strip" data-testid="market-strip">
        <PanelState lang={lang} kind="loading" />
      </div>
    );
  }

  return (
    <div className="uc-market-strip" data-testid="market-strip">
      {chips.map((c) => {
        const chg = c.change_pct == null ? null : Number(c.change_pct);
        const dir = direction(chg);
        const isBasis = c.symbol === "VN30F1M";
        const basis =
          c.basis_pts == null || c.basis_pts === "" ? null : Number(c.basis_pts);
        const noData = isBasis && (c.note === "NO_DATA" || c.last == null);
        return (
          <div key={c.symbol || "chip"} className="uc-market-chip" data-contract={c.contract || undefined}>
            <span className="uc-sym">
              {isBasis ? `${c.symbol} · ${t(lang, "market.basis")}` : c.symbol}
            </span>
            <span className="uc-last">
              {noData ? t(lang, "state.noData") : formatPrice(c.last, lang)}
            </span>
            <span className={`uc-chg ${chg == null || noData ? "none" : dir}`}>
              {chg == null || noData
                ? "—"
                : `${chg >= 0 ? "+" : ""}${chg.toLocaleString(lang === "en" ? "en-US" : "vi-VN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}%`}
            </span>
            {isBasis ? (
              <span
                className="uc-chg"
                style={{
                  color:
                    basis == null
                      ? "var(--muted)"
                      : basis >= 0
                        ? "var(--up)"
                        : "var(--down)",
                  fontFamily: "var(--font-num)",
                  fontSize: 11,
                }}
                title={c.contract || undefined}
              >
                {basis == null || noData
                  ? `${t(lang, "market.basis")}: —`
                  : `${t(lang, "market.basis")}: ${basis >= 0 ? "+" : ""}${basis.toLocaleString(
                      lang === "en" ? "en-US" : "vi-VN",
                      { minimumFractionDigits: 2, maximumFractionDigits: 2 },
                    )}`}
              </span>
            ) : null}
            <Spark values={c.spark || []} dir={dir} />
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
        <span className="uc-chg" style={{ color: "var(--mk-ref)" }}>
          {t(lang, "market.unchanged")}: {breadth.unchanged ?? "—"}
        </span>
      </div>
      <div className="uc-market-chip" data-testid="tile-matched">
        <span className="uc-sym">{t(lang, "market.matched")}</span>
        <span className="uc-last">{formatVnd(tiles.total_matched_vnd, lang)}</span>
      </div>
      <div className="uc-market-chip" data-testid="tile-liquidity-adv20">
        <span className="uc-sym">{t(lang, "market.liquidityVsAdv20")}</span>
        <span className="uc-last">
          {tiles.liquidity_vs_adv20 == null
            ? "—"
            : formatPct(Number(tiles.liquidity_vs_adv20), lang, { asFraction: true, digits: 1 })}
        </span>
      </div>
      <div className="uc-market-chip" data-testid="tile-foreign-net">
        <span className="uc-sym">{t(lang, "market.foreignNet")}</span>
        <span className={`uc-last uc-chg ${foreignNet == null ? "none" : direction(foreignNet)}`}>
          {formatVnd(tiles.foreign_net_vnd, lang)}
        </span>
      </div>
      <div className="uc-market-chip" data-testid="tile-oi">
        <span className="uc-sym">{t(lang, "market.vn30fOi")}</span>
        <span className="uc-last">{formatQty(tiles.vn30f_oi, lang)}</span>
      </div>
      <div className="uc-market-chip" data-testid="tile-phase">
        <span className="uc-sym">{t(lang, "market.phase")}</span>
        <span className="uc-last">{phaseLabel(lang, tiles.session_phase)}</span>
      </div>
    </div>
  );
}
