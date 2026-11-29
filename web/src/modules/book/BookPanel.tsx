import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AgGridReact } from "ag-grid-react";
import type { ColDef, ICellRendererParams } from "ag-grid-community";
import { connect } from "echarts";
import { apiGet } from "../../api/client";
import { PanelTitleStrip } from "../../components/PanelTitleStrip";
import { SymbolCombobox } from "../../components/SymbolCombobox";
import { PanelState } from "../../components/PanelState";
import { QuickRead } from "../../components/QuickRead";
import { ChartFrame } from "../../components/ChartFrame";
import { InCellBar } from "../../components/InCellBar";
import { SeverityTag } from "../../components/SeverityTag";
import { t } from "../../i18n";
import { gridLocaleText } from "../../i18n/labels";
import type { Lang } from "../../state/prefs";
import { formatClock } from "../../format/time";
import { BookEventInspector } from "./BookEventInspector";
import { BookTerrain } from "./BookTerrain";
import { bookEventDetailLine } from "./bookEventDetail";
import { buildGridTheme, gridDefaultColDef } from "../../theme/agGridTheme";
import { fitAgGridToViewport } from "../../utils/fitAgGrid";
import {
  bareSeriesName,
  categoryAxisLabel,
  chartGrid,
  chartLegend,
  useChartColors,
  formatGmt7Hm,
  monoTooltip,
  timeDataZoom,
  valueAxis,
} from "../../charts/ucChart";
import { whenLoaded } from "../../format/pending";

connect("book-module");

type RankRow = {
  symbol?: string;
  side?: string;
  severity?: string;
  z_cr?: number | null;
  qty_vnd?: number | null;
  pulled_vnd?: number | null;
};

export function BookPanel({
  lang,
  date,
  slot,
  refreshKey,
  focusSymbol,
}: {
  lang: Lang;
  date: string;
  slot: string;
  refreshKey: number;
  focusSymbol?: string;
}) {
  const theme = useMemo(() => buildGridTheme("quartz"), []);
  const [eventId, setEventId] = useState<number | null>(null);
  const [symbol, setSymbol] = useState<string | null>(null);
  useEffect(() => {
    if (focusSymbol) setSymbol(focusSymbol.toUpperCase());
  }, [focusSymbol]);
  const [wholeDay, setWholeDay] = useState(true); // day events by default; slot filter optional
  /** Default PULL+REPRICE; optional SWEEP / STALE toggles. */
  const [showSweep, setShowSweep] = useState(false);
  const [showStale, setShowStale] = useState(false);
  useEffect(() => {
    const onOpen = (e: Event) => {
      const id = (e as CustomEvent<{ eventId?: number }>).detail?.eventId;
      if (id != null && Number.isFinite(Number(id))) setEventId(Number(id));
    };
    window.addEventListener("uc:open-book-event", onOpen);
    return () => window.removeEventListener("uc:open-book-event", onOpen);
  }, []);
  const kindsParam = useMemo(() => {
    const keep = ["PULL", "REPRICE"];
    if (showSweep) keep.push("SWEEP");
    if (showStale) {
      keep.push("STALE");
      keep.push("STALE_BOOK");
    }
    return keep.join(",");
  }, [showSweep, showStale]);

  const day = useQuery({
    queryKey: ["book", date, slot, wholeDay, kindsParam, refreshKey],
    queryFn: () =>
      apiGet<{
        ranking?: RankRow[];
        events?: Record<string, unknown>[];
        day_pulls?: Record<string, unknown>[];
        events_from?: string;
        STALE_BOOK_totals?: number;
        day_pull_count?: number;
        day_reprice_count?: number;
        bars?: { ts?: string; vol?: number }[];
        quick_read?: { vi?: string; en?: string };
      }>(
        `/book/${date}?at=${encodeURIComponent(slot)}&kinds=${encodeURIComponent(kindsParam)}${
          wholeDay ? "&whole_day=true" : ""
        }`,
      ),
  });
  const timeline = useQuery({
    queryKey: ["book-timeline", date, symbol, refreshKey],
    queryFn: () =>
      apiGet<{
        bars?: { bar_end?: string; last_px?: number | string; mid_px?: number | string }[];
        markers?: {
          event_id?: number;
          ts?: string;
          kind?: string;
          price?: number | string;
        }[];
        stale_by_minute?: { ts?: string; n?: number }[];
      }>(`/book/${date}/timeline?symbol=${encodeURIComponent(symbol!)}`),
    enabled: !!symbol,
  });
  const data = day.data?.body.data;
  const ranking = (data?.ranking || []) as RankRow[];
  const events = (data?.events || []) as Record<string, unknown>[];
  const eventRows = Math.min(10, Math.max(3, events.length));
  const eventsGridH = 24 + eventRows * 22;
  const eventsFromDay = data?.events_from === "day";
  const tl = timeline.data?.body.data;

  // Prefer ranking symbol; else first event — keeps 1m chart filling remaining height
  useEffect(() => {
    if (symbol) return;
    const fromRank = ranking[0]?.symbol;
    if (fromRank) {
      setSymbol(String(fromRank));
      return;
    }
    const fromEvt = events[0]?.symbol;
    if (fromEvt) setSymbol(String(fromEvt));
  }, [ranking, events, symbol]);

  // Default selected event = first PULL with a real id (else first); page still renders without one
  useEffect(() => {
    if (eventId != null) return;
    const withId = events.filter((e) => e.event_id != null && Number(e.event_id) > 0);
    const pull = withId.find((e) => String(e.kind || "").toUpperCase() === "PULL");
    const first = pull || withId[0];
    if (first?.event_id != null) setEventId(Number(first.event_id));
  }, [events, eventId]);

  const maxZ = useMemo(() => {
    let m = 1;
    for (const r of ranking) m = Math.max(m, Math.abs(Number(r.z_cr) || 0));
    return m;
  }, [ranking]);
  const rankCols = useMemo<ColDef<RankRow>[]>(
    () => [
      {
        field: "symbol",
        headerName: t(lang, "col.symbol"),
        minWidth: 72,
        flex: 0.8,
        pinned: "left",
      },
      {
        field: "side",
        headerName: t(lang, "col.side"),
        minWidth: 64,
        flex: 0.6,
        valueFormatter: (p) => {
          const u = String(p.value || "").toUpperCase();
          const key = `side.${u}`;
          const lab = t(lang, key);
          return lab !== key ? lab : u || "—";
        },
      },
      {
        field: "severity",
        headerName: t(lang, "col.severity"),
        minWidth: 96,
        flex: 1,
        cellRenderer: (p: ICellRendererParams<RankRow>) => (
          <SeverityTag lang={lang} value={p.value as string | null} />
        ),
      },
      {
        field: "z_cr",
        headerName: "|z|",
        minWidth: 96,
        flex: 1,
        type: "rightAligned",
        cellClass: "uc-num",
        cellRenderer: (p: ICellRendererParams<RankRow>) => {
          const v = p.value as number | null;
          const text =
            v == null || Number.isNaN(Number(v)) ? "—" : Number(v).toFixed(2);
          return <InCellBar value={v} max={maxZ} text={text} tone="accent" />;
        },
      },
    ],
    [lang, maxZ],
  );

  const eventCols = useMemo<ColDef[]>(
    () => [
      {
        field: "event_id",
        headerName: "ID",
        minWidth: 64,
        flex: 0.5,
        cellClass: "uc-num",
        type: "rightAligned",
      },
      {
        field: "ts",
        headerName: t(lang, "col.time"),
        minWidth: 80,
        flex: 0.8,
        cellClass: "uc-num",
        valueFormatter: (p) => formatClock(p.value as string),
      },
      { field: "symbol", headerName: t(lang, "col.symbol"), minWidth: 72, flex: 0.7 },
      {
        field: "kind",
        headerName: t(lang, "col.kind"),
        minWidth: 88,
        flex: 0.9,
        cellRenderer: (p: ICellRendererParams) => (
          <SeverityTag lang={lang} value={p.value as string | null} kind="class" />
        ),
      },
      {
        field: "side",
        headerName: t(lang, "col.side"),
        minWidth: 64,
        flex: 0.5,
        valueFormatter: (p) => {
          const u = String(p.value || "").toUpperCase();
          const key = `side.${u}`;
          const lab = t(lang, key);
          return lab !== key ? lab : u || "—";
        },
      },
      {
        colId: "detail",
        headerName: t(lang, "col.detail"),
        minWidth: 220,
        flex: 2,
        valueGetter: (p) => (p.data ? bookEventDetailLine(lang, p.data) : "—"),
        tooltipValueGetter: (p) => String(p.value ?? ""),
      },
    ],
    [lang],
  );

  const colors = useChartColors();
  const chartOption = useMemo(() => {
    const pxSeries = (tl?.bars || [])
      .map((b) => {
        const ms = b.bar_end ? Date.parse(String(b.bar_end)) : NaN;
        const px = b.last_px ?? b.mid_px;
        return Number.isFinite(ms) && px != null
          ? ([ms, Number(px)] as [number, number])
          : null;
      })
      .filter(Boolean) as [number, number][];
    const kindColor = (k: string) => {
      const u = k.toUpperCase();
      if (u === "PULL") return colors.warn;
      if (u === "WALL") return colors.notice;
      return colors.accent;
    };
    const markers = (tl?.markers || [])
      .map((m) => {
        const ms = m.ts ? Date.parse(String(m.ts)) : NaN;
        if (!Number.isFinite(ms)) return null;
        return {
          value: [ms, Number(m.price ?? 0)] as [number, number],
          eventId: m.event_id,
          kind: m.kind || "",
          itemStyle: { color: kindColor(String(m.kind || "")) },
        };
      })
      .filter(Boolean) as {
      value: [number, number];
      eventId?: number;
      kind: string;
      itemStyle: { color: string };
    }[];
    const stale = (tl?.stale_by_minute || [])
      .map((s) => {
        const ms = s.ts ? Date.parse(String(s.ts)) : NaN;
        return Number.isFinite(ms) ? ([ms, s.n ?? 0] as [number, number]) : null;
      })
      .filter(Boolean) as [number, number][];
    return {
      backgroundColor: "transparent",
      animation: false,
      grid: chartGrid(),
      tooltip: monoTooltip(colors, lang, {
        [bareSeriesName(t(lang, "col.price"))]: "price",
        [t(lang, "book.stalePerMin")]: "count",
      }),
      dataZoom: timeDataZoom(),
      legend: chartLegend(colors, [
        bareSeriesName(t(lang, "col.price")),
        t(lang, "book.stalePerMin"),
      ]),
      xAxis: {
        type: "time" as const,
        axisLabel: {
          ...categoryAxisLabel(colors),
          formatter: (v: number) => formatGmt7Hm(v),
        },
      },
      yAxis: [
        valueAxis(colors, lang, "price", {
          scale: true,
          splitLine: { lineStyle: { color: colors.grid } },
        }),
        valueAxis(colors, lang, "count", {
          splitLine: { show: false },
        }),
      ],
      series: [
        {
          name: bareSeriesName(t(lang, "col.price")),
          type: "line" as const,
          showSymbol: false,
          yAxisIndex: 0,
          data: pxSeries,
          lineStyle: { width: 1.5, color: colors.accent },
          itemStyle: { color: colors.accent },
        },
        {
          name: "markers",
          type: "scatter" as const,
          yAxisIndex: 0,
          symbol: "triangle",
          symbolSize: 10,
          data: markers.map((m) => ({
            value: m.value,
            eventId: m.eventId,
            itemStyle: m.itemStyle,
          })),
        },
        {
          name: t(lang, "book.stalePerMin"),
          type: "bar" as const,
          yAxisIndex: 1,
          data: stale,
          itemStyle: { color: colors.warn, opacity: 0.55 },
          barMaxWidth: 5,
          barGap: "10%",
        },
      ],
    };
  }, [tl, colors, lang]);

  return (
    <div className="uc-panel-stack" data-testid="book-panel">
      <PanelTitleStrip
        lang={lang}
        title={t(lang, "nav.book")}
        descKey="panel.desc.book"
        dateSlot={`${date} ${slot}`}
        quality={day.data?.body.quality}
        runId={day.data?.body.run_id}
        configHash={day.data?.body.engine_config_hash}
        stageHint={day.data?.body.stage_hint}
        dqFlags={day.data?.body.dq_flags}
        pending={day.isLoading}
      />
      <QuickRead lang={lang} payload={data?.quick_read} />
      {day.isLoading ? <PanelState lang={lang} kind="loading" /> : null}
      <div
        style={{
          padding: "0 10px",
          color: "var(--muted)",
          display: "flex",
          alignItems: "center",
          gap: 12,
          fontFamily: "var(--font-ui)",
        }}
      >
        <label className="uc-symbol-pick">
          {t(lang, "pretrade.symbol")}
          <SymbolCombobox
            lang={lang}
            value={symbol || ""}
            onChange={setSymbol}
            testId="book-symbol"
            width={80}
          />
        </label>
        <span>
          {t(lang, "book.staleTotal")}:{" "}
          <span style={{ fontFamily: "var(--font-num)" }}>
            {whenLoaded(lang, day.isLoading, String(data?.STALE_BOOK_totals ?? "—"))}
          </span>
        </span>
        <label>
          <input
            type="checkbox"
            checked={wholeDay}
            onChange={(e) => setWholeDay(e.target.checked)}
            data-testid="book-whole-day"
          />{" "}
          {wholeDay ? t(lang, "book.wholeDay") : t(lang, "book.slotWindow")}
        </label>
      </div>
      {ranking.length === 0 ? (
        <div className="uc-empty-one-line" data-testid="book-ranking">
          {whenLoaded(lang, day.isLoading, t(lang, "book.rankingEmpty"))}
        </div>
      ) : (
        <div
          className="ag-theme-uc uc-panel-grow"
          style={{ flex: "0 1 28%", minHeight: 80, width: "100%" }}
          data-testid="book-ranking"
        >
          <AgGridReact
            theme={theme}
            rowData={ranking}
            columnDefs={rankCols}
            defaultColDef={gridDefaultColDef}
            key={lang} // AG Grid reads localeText only at creation
            localeText={gridLocaleText(lang)}
            onGridSizeChanged={(e) => fitAgGridToViewport(e.api)}
            onFirstDataRendered={(e) => fitAgGridToViewport(e.api)}
            onRowClicked={(e) => {
              const s = (e.data as RankRow | undefined)?.symbol;
              if (s) setSymbol(s);
            }}
          />
        </div>
      )}
      <div
        style={{
          padding: "0 10px",
          display: "flex",
          alignItems: "center",
          gap: 12,
          fontFamily: "var(--font-ui)",
          fontSize: 12,
        }}
      >
        <strong>{t(lang, "book.events")}</strong>
        <span style={{ color: "var(--muted)", fontFamily: "var(--font-num)" }}>
          {data?.day_pull_count != null || data?.day_reprice_count != null
            ? `${data?.day_pull_count ?? "—"} ${t(lang, "book.pullCount")} · ${data?.day_reprice_count ?? "—"} ${t(lang, "book.repriceCount")}`
            : `${t(lang, "book.pullCount")} · ${t(lang, "book.repriceCount")}`}
        </span>
        {eventsFromDay ? (
          <span
            data-testid="book-day-pulls-note"
            style={{ color: "var(--warn)", marginLeft: 8 }}
          >
            {lang === "en"
              ? "No events in this slot — showing day’s pulls/reprices"
              : "Không có sự kiện trong khung — hiện rút lệnh/dời giá cả ngày"}
          </span>
        ) : null}
        <label>
          <input
            type="checkbox"
            checked={showSweep}
            onChange={(e) => setShowSweep(e.target.checked)}
            data-testid="book-filter-sweep"
          />{" "}
          {t(lang, "book.filterSweep")}
        </label>
        <label>
          <input
            type="checkbox"
            checked={showStale}
            onChange={(e) => setShowStale(e.target.checked)}
            data-testid="book-filter-stale"
          />{" "}
          {t(lang, "book.filterStale")}
        </label>
      </div>
      <div
        className="ag-theme-uc uc-panel-grow"
        style={{
          flex: "0 0 auto",
          height: eventsGridH,
          minHeight: eventsGridH,
          width: "100%",
        }}
        data-testid="book-events"
        data-uc-section="book-events"
      >
        <AgGridReact
          theme={theme}
          rowData={events}
          loading={day.isLoading}
          columnDefs={eventCols}
          defaultColDef={gridDefaultColDef}
          key={lang} // AG Grid reads localeText only at creation
          localeText={gridLocaleText(lang)}
          onGridSizeChanged={(e) => fitAgGridToViewport(e.api)}
          onFirstDataRendered={(e) => fitAgGridToViewport(e.api)}
          onRowClicked={(e) => {
            const row = e.data as { event_id?: number; symbol?: string };
            setEventId(Number(row?.event_id));
            if (row?.symbol) setSymbol(String(row.symbol));
          }}
        />
      </div>
      {eventId != null ? (
        <div style={{ maxHeight: "28%", overflow: "auto", minHeight: 0 }}>
          <BookEventInspector lang={lang} eventId={eventId} />
        </div>
      ) : null}
      {symbol ? (
        <>
          <div
            className="uc-chart-host"
            data-uc-section="book-timeline"
            style={{ flex: "1 1 260px", minHeight: 260 }}
          >
            <ChartFrame
              lang={lang}
              title={`${t(lang, "book.timeline")} · ${symbol}`}
              option={chartOption}
              loading={timeline.isLoading}
              fill
              group="book-module"
              exportName={`book-timeline-${symbol}`}
              onClick={(p) => {
                const data = p.data as { eventId?: number } | undefined;
                if (data?.eventId != null) setEventId(Number(data.eventId));
              }}
            />
          </div>
          <BookTerrain lang={lang} date={date} symbol={symbol} />
        </>
      ) : null}
    </div>
  );
}
