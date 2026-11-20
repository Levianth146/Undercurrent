import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AgGridReact } from "ag-grid-react";
import type { ColDef, ICellRendererParams } from "ag-grid-community";
import { connect } from "echarts";
import { apiGet } from "../../api/client";
import { PanelTitleStrip } from "../../components/PanelTitleStrip";
import { PanelState } from "../../components/PanelState";
import { QuickRead } from "../../components/QuickRead";
import { ChartFrame } from "../../components/ChartFrame";
import { InCellBar } from "../../components/InCellBar";
import { SeverityTag } from "../../components/SeverityTag";
import { t } from "../../i18n";
import { gridLocaleText } from "../../i18n/labels";
import type { Lang } from "../../state/prefs";
import { formatClock } from "../../format/time";
import { formatVnd } from "../../format/vnd";
import { formatPrice } from "../../format/price";
import { formatQty } from "../../format/qty";
import { BookEventInspector } from "./BookEventInspector";
import { buildGridTheme, gridDefaultColDef } from "../../theme/agGridTheme";
import { cssChartColors, monoTooltip, timeDataZoom } from "../../charts/ucChart";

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
}: {
  lang: Lang;
  date: string;
  slot: string;
  refreshKey: number;
}) {
  const theme = useMemo(() => buildGridTheme("quartz"), []);
  const [eventId, setEventId] = useState<number | null>(null);
  const [eventTs, setEventTs] = useState<string | null>(null);
  const [wholeDay, setWholeDay] = useState(false);
  useEffect(() => {
    const onOpen = (e: Event) => {
      const id = (e as CustomEvent<{ eventId?: number }>).detail?.eventId;
      if (id != null && Number.isFinite(Number(id))) setEventId(Number(id));
    };
    window.addEventListener("uc:open-book-event", onOpen);
    return () => window.removeEventListener("uc:open-book-event", onOpen);
  }, []);
  const day = useQuery({
    queryKey: ["book", date, slot, wholeDay, refreshKey],
    queryFn: () =>
      apiGet<{
        ranking?: RankRow[];
        events?: Record<string, unknown>[];
        STALE_BOOK_totals?: number;
        bars?: { ts?: string; vol?: number }[];
        quick_read?: { vi?: string; en?: string };
      }>(
        `/book/${date}?at=${encodeURIComponent(slot)}${wholeDay ? "&whole_day=true" : ""}`,
      ),
  });
  const barsQ = useQuery({
    queryKey: ["bars", date, eventId, refreshKey],
    queryFn: async () => {
      const sym = (day.data?.body.data?.events || []).find(
        (e) => Number(e.event_id) === eventId,
      ) as { symbol?: string } | undefined;
      if (!sym?.symbol) return null;
      return apiGet<{ items?: { ts?: string; volume?: number; vol?: number }[] }>(
        `/bars/${date}/${sym.symbol}`,
      );
    },
    enabled: eventId != null,
  });
  const data = day.data?.body.data;
  const ranking = (data?.ranking || []) as RankRow[];
  const events = (data?.events || []) as Record<string, unknown>[];
  const barItems =
    barsQ.data?.body.data?.items ||
    (data?.bars as { ts?: string; vol?: number; volume?: number }[]) ||
    [];

  const maxZ = useMemo(() => {
    let m = 1;
    for (const r of ranking) m = Math.max(m, Math.abs(Number(r.z_cr) || 0));
    return m;
  }, [ranking]);
  const maxPull = useMemo(() => {
    let m = 1;
    for (const e of events) {
      const det = (e.details || {}) as Record<string, unknown>;
      const vnd =
        Number(det.qty_vnd) ||
        Number(e.price ?? e.px ?? 0) * Number(e.qty ?? 0) ||
        0;
      m = Math.max(m, Math.abs(vnd));
    }
    return m;
  }, [events]);

  const rankCols = useMemo<ColDef<RankRow>[]>(
    () => [
      { field: "symbol", headerName: t(lang, "col.symbol"), width: 80, pinned: "left" },
      { field: "side", headerName: t(lang, "col.side"), width: 70 },
      {
        field: "severity",
        headerName: t(lang, "col.severity"),
        width: 100,
        cellRenderer: (p: ICellRendererParams<RankRow>) => (
          <SeverityTag lang={lang} value={p.value as string | null} />
        ),
      },
      {
        field: "z_cr",
        headerName: "|z|",
        width: 100,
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
        width: 70,
        cellClass: "uc-num",
        type: "rightAligned",
      },
      {
        field: "ts",
        headerName: t(lang, "col.time"),
        width: 90,
        cellClass: "uc-num",
        valueFormatter: (p) => formatClock(p.value as string),
      },
      { field: "symbol", headerName: t(lang, "col.symbol"), width: 80 },
      {
        field: "kind",
        headerName: t(lang, "col.kind"),
        width: 90,
        cellRenderer: (p: ICellRendererParams) => (
          <SeverityTag lang={lang} value={p.value as string | null} kind="class" />
        ),
      },
      { field: "side", headerName: t(lang, "col.side"), width: 70 },
      {
        field: "price",
        headerName: t(lang, "col.price"),
        width: 110,
        type: "rightAligned",
        cellClass: "uc-num",
        valueGetter: (p) => p.data?.price ?? p.data?.px,
        valueFormatter: (p) => formatPrice(p.value as string | number | null | undefined, lang),
      },
      {
        field: "qty",
        headerName: t(lang, "col.wallQtyT0"),
        width: 100,
        type: "rightAligned",
        cellClass: "uc-num",
        valueGetter: (p) => {
          const det = (p.data?.details || {}) as Record<string, unknown>;
          return det.wall_qty_t0 ?? p.data?.qty;
        },
        valueFormatter: (p) => formatQty(p.value as number | null | undefined, lang),
      },
      {
        colId: "net_cancel",
        headerName: t(lang, "col.netCancel"),
        width: 100,
        type: "rightAligned",
        cellClass: "uc-num",
        valueGetter: (p) => {
          const det = (p.data?.details || {}) as Record<string, unknown>;
          return det.net_cancel ?? null;
        },
        valueFormatter: (p) => formatQty(p.value as number | null | undefined, lang),
      },
      {
        colId: "value_vnd",
        headerName: t(lang, "col.valueVnd"),
        width: 130,
        type: "rightAligned",
        cellClass: "uc-num",
        valueGetter: (p) => {
          const det = (p.data?.details || {}) as Record<string, unknown>;
          if (det.qty_vnd != null) return Number(det.qty_vnd);
          const px = Number(p.data?.price ?? p.data?.px ?? 0);
          const qty = Number(p.data?.qty ?? 0);
          return px && qty ? px * qty : null;
        },
        cellRenderer: (p: ICellRendererParams) => {
          const v = p.value as number | null;
          const text = v == null ? "—" : formatVnd(v, lang);
          return <InCellBar value={v} max={maxPull} text={text} tone="warn" />;
        },
      },
    ],
    [lang, maxPull],
  );

  const colors = useMemo(() => cssChartColors(), []);
  const chartOption = useMemo(() => {
    const seriesData = barItems
      .map((b) => {
        const ms = b.ts ? Date.parse(b.ts) : NaN;
        if (!Number.isFinite(ms)) return null;
        return [ms, b.vol ?? b.volume ?? 0] as [number, number];
      })
      .filter(Boolean) as [number, number][];
    const markMs = eventTs ? Date.parse(eventTs) : NaN;
    const markY = Number.isFinite(markMs)
      ? (seriesData.find((d) => Math.abs(d[0] - markMs) < 60_000)?.[1] ?? 0)
      : 0;
    return {
      backgroundColor: "transparent",
      animation: false,
      grid: { left: 40, right: 12, top: 16, bottom: 48 },
      tooltip: monoTooltip(colors),
      dataZoom: timeDataZoom(),
      xAxis: {
        type: "time" as const,
        axisLabel: { color: colors.muted, fontSize: 10 },
      },
      yAxis: {
        type: "value" as const,
        axisLabel: { color: colors.muted, fontSize: 10 },
        splitLine: { lineStyle: { color: colors.grid } },
      },
      series: [
        {
          type: "bar" as const,
          data: seriesData,
          itemStyle: { color: colors.accent },
          markPoint:
            Number.isFinite(markMs)
              ? {
                  symbol: "triangle",
                  symbolSize: 10,
                  itemStyle: { color: colors.warn },
                  data: [{ name: "evt", coord: [markMs, markY] }],
                }
              : undefined,
        },
      ],
    };
  }, [barItems, eventTs, colors]);

  return (
    <div className="uc-panel-stack">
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
      />
      <QuickRead lang={lang} payload={data?.quick_read} />
      {day.isLoading ? <PanelState lang={lang} kind="loading" /> : null}
      <div
        style={{
          padding: "0 10px",
          color: "var(--muted)",
          display: "flex",
          gap: 12,
          fontFamily: "var(--font-ui)",
        }}
      >
        <span>
          {t(lang, "book.staleTotal")}:{" "}
          <span style={{ fontFamily: "var(--font-mono)" }}>{data?.STALE_BOOK_totals ?? "—"}</span>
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
      <div className="ag-theme-uc" style={{ height: 160 }} data-testid="book-ranking">
        <AgGridReact
          theme={theme}
          rowData={ranking}
          columnDefs={rankCols}
          defaultColDef={gridDefaultColDef}
          localeText={{
            ...gridLocaleText(lang),
            noRowsToShow: t(lang, "book.rankingEmpty"),
          }}
          overlayNoRowsTemplate={`<span style="padding:8px;color:var(--muted)">${t(lang, "book.rankingEmpty")}</span>`}
          headerHeight={24}
          rowHeight={22}
        />
      </div>
      <strong style={{ padding: "0 10px", fontFamily: "var(--font-ui)" }}>{t(lang, "book.events")}</strong>
      <div className="ag-theme-uc" style={{ height: 160 }}>
        <AgGridReact
          theme={theme}
          rowData={events}
          columnDefs={eventCols}
          defaultColDef={gridDefaultColDef}
          localeText={gridLocaleText(lang)}
          headerHeight={24}
          rowHeight={22}
          onRowClicked={(e) => {
            setEventId(Number((e.data as { event_id?: number })?.event_id));
            setEventTs(String((e.data as { ts?: string })?.ts || ""));
          }}
        />
      </div>
      {eventId != null ? <BookEventInspector lang={lang} eventId={eventId} /> : null}
      {barItems.length ? (
        <ChartFrame
          lang={lang}
          title={t(lang, "book.events")}
          option={chartOption}
          height={160}
          group="book-module"
          exportName={`book-bars-${eventId ?? "day"}`}
          onClick={() => {
            /* markPoint click already selected via grid */
          }}
        />
      ) : null}
    </div>
  );
}
