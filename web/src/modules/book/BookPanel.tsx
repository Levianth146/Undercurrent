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
import { formatPrice } from "../../format/price";
import { BookEventInspector } from "./BookEventInspector";
import { buildGridTheme, gridDefaultColDef } from "../../theme/agGridTheme";

function inSlotWindow(ts: string | undefined, slot: string, wholeDay: boolean): boolean {
  if (wholeDay || !ts || !slot) return true;
  const clock = formatClock(ts);
  if (clock === "—") return true;
  // Slot HH:MM → window [slot, slot+1min) loosely: same HH:MM prefix hour bucket
  const [sh, sm] = slot.split(":").map(Number);
  const [th, tm] = clock.split(":").map(Number);
  if ([sh, sm, th, tm].some((x) => Number.isNaN(x))) return true;
  const slotMin = sh * 60 + sm;
  const tMin = th * 60 + tm;
  return tMin >= slotMin && tMin < slotMin + 5;
}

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
  const ranking = data?.ranking || [];
  const eventsAll = (data?.events || []) as Record<string, unknown>[];
  const events = eventsAll.filter((e) =>
    inSlotWindow(String(e.ts || ""), slot, wholeDay),
  );
  const barItems =
    barsQ.data?.body.data?.items ||
    (data?.bars as { ts?: string; vol?: number; volume?: number }[]) ||
    [];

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
        width: 110,
        type: "rightAligned",
        cellClass: "uc-num",
        valueGetter: (p) => p.data?.price ?? p.data?.px,
        valueFormatter: (p) => formatPrice(p.value as string | number | null | undefined, lang),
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
      <div style={{ padding: 4, color: "var(--muted)", display: "flex", gap: 12, fontFamily: "var(--font-ui)" }}>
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
      <strong style={{ padding: "4px 8px", fontFamily: "var(--font-ui)" }}>{t(lang, "book.events")}</strong>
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
        <ReactECharts
          style={{ height: 140 }}
          option={{
            backgroundColor: "transparent",
            grid: { left: 36, right: 12, top: 12, bottom: 24 },
            xAxis: {
              type: "category",
              data: barItems.map((b) => formatClock(b.ts)),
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
                data: barItems.map((b) => b.vol ?? b.volume ?? 0),
                itemStyle: { color: "var(--accent)" },
                markPoint: eventTs
                  ? {
                      symbol: "triangle",
                      symbolSize: 10,
                      itemStyle: { color: "var(--warn)" },
                      data: [
                        {
                          name: "evt",
                          coord: [
                            formatClock(eventTs),
                            barItems.find((b) => formatClock(b.ts) === formatClock(eventTs))?.vol ??
                              barItems.find((b) => formatClock(b.ts) === formatClock(eventTs))
                                ?.volume ??
                              0,
                          ],
                        },
                      ],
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
