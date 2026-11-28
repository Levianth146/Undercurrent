import { useEffect, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import ReactECharts from "echarts-for-react";
import type { EChartsType } from "echarts";
import { apiGet } from "../../api/client";
import { t } from "../../i18n";
import { alertTypeLabel } from "../../i18n/labels";
import type { Lang } from "../../state/prefs";
import { formatClockHm } from "../../format/time";
import { categoryAxisLabel, useChartColors, exportChartPng, registerChart } from "../../charts/ucChart";
import {
  buildGridHeatmapOption,
  buildSurface3DOption,
  loadEchartsGl,
  nearestGridIndex,
  type Grid2D,
} from "../../charts/surface3d";

type Marker = {
  event_id?: number;
  ts?: string;
  kind?: string;
  side?: string;
  price?: number | string;
  qty?: number;
};

type TerrainPayload = {
  times?: string[];
  level_offsets?: number[];
  qty?: number[][];
  prices?: (string | null)[][];
  markers?: Marker[];
};

type ViewMode = "2d" | "3d";

function terrainGrid(data: TerrainPayload | undefined): Grid2D {
  const offsets = data?.level_offsets || [];
  const times = data?.times || [];
  const qty = data?.qty || [];
  return {
    xLabels: times.map((ts) => formatClockHm(ts)),
    yLabels: offsets.map((o) => String(o)),
    values: offsets.map((_, oi) =>
      times.map((_, ti) => {
        const row = qty[ti];
        const v = row?.[oi];
        return v != null ? Number(v) : NaN;
      }),
    ),
    xNumeric: times.map((_, i) => i),
    yNumeric: [...offsets],
  };
}

function markerPoints(
  data: TerrainPayload | undefined,
  lang: Lang,
): { x: number; y: number; name?: string }[] {
  const markers = data?.markers || [];
  const times = data?.times || [];
  const prices = data?.prices || [];
  const offsets = data?.level_offsets || [];
  const out: { x: number; y: number; name?: string }[] = [];
  for (const m of markers) {
    if (m.kind !== "PULL" && m.kind !== "WALL") continue;
    const ts = m.ts;
    if (!ts) continue;
    const minute = ts.slice(0, 16);
    let xi = times.findIndex((t) => String(t).startsWith(minute.slice(0, 13)));
    if (xi < 0) {
      const target = new Date(ts).getTime();
      xi = nearestGridIndex(
        times.map((t) => new Date(t).getTime()),
        target,
      );
    }
    if (xi < 0) continue;
    const px = Number(m.price);
    let yi = Math.floor(offsets.length / 2);
    const row = prices[xi];
    if (row?.length && Number.isFinite(px)) {
      let best = 0;
      let bestD = Infinity;
      for (let i = 0; i < row.length; i++) {
        const p = row[i];
        if (p == null) continue;
        const d = Math.abs(Number(p) - px);
        if (d < bestD) {
          bestD = d;
          best = i;
        }
      }
      yi = best;
    }
    out.push({
      x: xi,
      y: yi,
      name: `${alertTypeLabel(lang, m.kind)}${m.event_id != null ? ` #${m.event_id}` : ""}`,
    });
  }
  return out;
}

export function BookTerrain({ lang, date, symbol }: { lang: Lang; date: string; symbol: string }) {
  const [view, setView] = useState<ViewMode>("2d");
  const [glOk, setGlOk] = useState(false);
  const chartRef = useRef<EChartsType | null>(null);
  const colors = useChartColors();

  useEffect(() => {
    if (view !== "3d") return;
    let cancelled = false;
    void loadEchartsGl().then(() => {
      if (!cancelled) setGlOk(true);
    });
    return () => {
      cancelled = true;
    };
  }, [view]);

  const q = useQuery({
    queryKey: ["book-terrain", date, symbol],
    queryFn: () =>
      apiGet<TerrainPayload>(
        `/book/${encodeURIComponent(date)}/terrain?symbol=${encodeURIComponent(symbol)}`,
      ),
    enabled: !!date && !!symbol,
  });

  const grid = useMemo(() => terrainGrid(q.data?.body.data), [q.data]);
  const marks = useMemo(() => markerPoints(q.data?.body.data, lang), [q.data, lang]);

  const option = useMemo(() => {
    if (!grid.xLabels.length || !grid.yLabels.length) {
      return { backgroundColor: "transparent", series: [] };
    }
    const common = {
      lang,
      colors,
      xName: t(lang, "col.time"),
      yName: t(lang, "book.levelOffset"),
      zName: t(lang, "book.terrainQty"),
      grid,
      zKind: "qty" as const,
      markPoints: marks,
      xAxisLabel: { ...categoryAxisLabel(colors), rotate: 0, hideOverlap: true, interval: "auto" as const },
      visualMapVertical: true,
    };
    if (view === "3d" && glOk) {
      return buildSurface3DOption(common);
    }
    return buildGridHeatmapOption(common);
  }, [grid, colors, lang, marks, view, glOk]);

  const title = `${t(lang, "book.terrain")} · ${symbol}`;
  const showChart = view === "2d" || glOk;

  return (
    <div
      className="uc-chart-host uc-panel-section"
      data-testid="book-terrain"
      data-uc-section="book-terrain"
      style={{ flex: "1 0 260px", minHeight: 260 }}
    >
      <div className="uc-chart-toolbar">
        <span>{title}</span>
        <span style={{ display: "flex", gap: 8, alignItems: "center" }}>
          <button type="button" aria-pressed={view === "3d"} onClick={() => setView("3d")}>
            {t(lang, "book.view3d")}
          </button>
          <button type="button" aria-pressed={view === "2d"} onClick={() => setView("2d")}>
            {t(lang, "book.view2d")}
          </button>
          <button
            type="button"
            data-testid="chart-export-png"
            onClick={() => exportChartPng(chartRef.current, `book-terrain-${symbol}`)}
          >
            {t(lang, "chart.exportPng")}
          </button>
        </span>
      </div>
      <div className="uc-chart-body" style={{ flex: "1 1 auto", minHeight: 220, width: "100%" }}>
        {showChart ? (
          <ReactECharts
            key={view}
            style={{ height: "100%", width: "100%" }}
            notMerge
            option={option}
            onChartReady={(c: EChartsType) => {
              chartRef.current = c;
              registerChart(c);
              c.resize();
            }}
          />
        ) : (
          <div style={{ padding: 12, color: "var(--muted)", fontFamily: "var(--font-ui)" }}>
            {t(lang, "state.loading")}
          </div>
        )}
      </div>
    </div>
  );
}