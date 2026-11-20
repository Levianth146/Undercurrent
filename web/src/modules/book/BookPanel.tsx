import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AgGridReact } from "ag-grid-react";
import type { ColDef } from "ag-grid-community";
import ReactECharts from "echarts-for-react";
import { apiGet } from "../../api/client";
import { PanelTitleStrip } from "../../components/PanelTitleStrip";
import { DisclaimerFooter } from "../../components/DisclaimerFooter";
import { PanelState } from "../../components/PanelState";
import { t } from "../../i18n";
import { gridLocaleText, severityLabel } from "../../i18n/labels";
import type { Lang } from "../../state/prefs";
import { formatClock } from "../../format/time";
import { formatVnd } from "../../format/vnd";
import { BookEventInspector } from "./BookEventInspector";
import { buildGridTheme, gridDefaultColDef } from "../../theme/agGridTheme";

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
  const day = useQuery({
    queryKey: ["book", date, slot, refreshKey],
    queryFn: () =>
      apiGet<{
        ranking?: object[];
        events?: Record<string, unknown>[];
        STALE_BOOK_totals?: number;
        bars?: { ts?: string; vol?: number }[];
      }>(`/book/${date}?at=${encodeURIComponent(slot)}`),
  });
  const data = day.data?.body.data;
  const ranking = data?.ranking || [];
  const events = (data?.events || []) as Record<string, unknown>[];
  const bars = data?.bars || [];

  const rankCols = useMemo<ColDef[]>(
    () => [
      { field: "symbol", headerName: t(lang, "col.symbol"), width: 80, pinned: "left" },
      { field: "side", headerName: t(lang, "col.side"), width: 70 },
      {
        field: "severity",
        headerName: t(lang, "col.severity"),
        width: 90,
        valueFormatter: (p) => severityLabel(lang, p.value as string),
      },
      {
        field: "z_cr",
        headerName: "|z|",
        width: 80,
        type: "rightAligned",
        cellClass: "uc-num",
      },
    ],
    [lang],
  );

  const eventCols = useMemo<ColDef[]>(
    () => [
      {
        field: "ts",
        headerName: t(lang, "col.time"),
        width: 90,
        cellClass: "uc-num",
        valueFormatter: (p) => formatClock(p.value as string),
      },
      { field: "symbol", headerName: t(lang, "col.symbol"), width: 80 },
      { field: "kind", headerName: t(lang, "col.kind"), width: 90 },
      { field: "side", headerName: t(lang, "col.side"), width: 70 },
      {
        field: "price",
        headerName: t(lang, "col.price"),
        width: 100,
        type: "rightAligned",
        cellClass: "uc-num",
        valueGetter: (p) => p.data?.price ?? p.data?.px,
      },
      {
        field: "qty",
        headerName: t(lang, "col.qty"),
        width: 80,
        type: "rightAligned",
        cellClass: "uc-num",
      },
      {
        colId: "value_vnd",
        headerName: t(lang, "col.valueVnd"),
        width: 120,
        type: "rightAligned",
        cellClass: "uc-num",
        valueGetter: (p) => {
          const px = Number(p.data?.price ?? p.data?.px ?? 0);
          const qty = Number(p.data?.qty ?? 0);
          return px && qty ? formatVnd(px * qty, lang) : "—";
        },
      },
      {
        field: "distance",
        headerName: t(lang, "col.distance"),
        width: 90,
        type: "rightAligned",
        cellClass: "uc-num",
      },
    ],
    [lang],
  );

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%" }}>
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
      {day.isLoading ? <PanelState lang={lang} kind="loading" /> : null}
      <div style={{ padding: 4, color: "var(--muted)" }}>
        {t(lang, "book.staleTotal")}: {data?.STALE_BOOK_totals ?? "—"}
      </div>
      <div className="ag-theme-uc" style={{ height: 160 }}>
        <AgGridReact
          theme={theme}
          rowData={ranking}
          columnDefs={rankCols}
          defaultColDef={gridDefaultColDef}
          localeText={gridLocaleText(lang)}
          headerHeight={24}
          rowHeight={22}
        />
      </div>
      <strong style={{ padding: "4px 8px" }}>{t(lang, "book.events")}</strong>
      <div className="ag-theme-uc" style={{ height: 160 }}>
        <AgGridReact
          theme={theme}
          rowData={events}
          columnDefs={eventCols}
          defaultColDef={gridDefaultColDef}
          localeText={gridLocaleText(lang)}
          headerHeight={24}
          rowHeight={22}
          onRowClicked={(e) => setEventId(Number((e.data as { event_id?: number })?.event_id))}
        />
      </div>
      {eventId != null ? <BookEventInspector lang={lang} eventId={eventId} /> : null}
      {bars.length ? (
        <ReactECharts
          style={{ height: 140 }}
          option={{
            backgroundColor: "transparent",
            grid: { left: 36, right: 12, top: 12, bottom: 24 },
            xAxis: {
              type: "category",
              data: bars.map((b) => formatClock(b.ts)),
              axisLabel: { color: "var(--muted)", fontSize: 10 },
            },
            yAxis: {
              type: "value",
              axisLabel: { color: "var(--muted)", fontSize: 10 },
              splitLine: { lineStyle: { color: "var(--grid)" } },
            },
            series: [
              {
                type: "bar",
                data: bars.map((b) => b.vol ?? 0),
                itemStyle: { color: "var(--accent)" },
                markPoint: eventId
                  ? {
                      data: [{ name: "evt", coord: [0, 0], symbol: "triangle", itemStyle: { color: "var(--warn)" } }],
                    }
                  : undefined,
              },
            ],
          }}
        />
      ) : null}
      <DisclaimerFooter lang={lang} />
    </div>
  );
}
