import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AgGridReact } from "ag-grid-react";
import type { ColDef } from "ag-grid-community";
import { apiGet } from "../../api/client";
import { PanelTitleStrip } from "../../components/PanelTitleStrip";
import { DisclaimerFooter } from "../../components/DisclaimerFooter";
import { PanelState } from "../../components/PanelState";
import { t } from "../../i18n";
import type { Lang } from "../../state/prefs";
import { BookEventInspector } from "./BookEventInspector";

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
  const [eventId, setEventId] = useState<number | null>(null);
  const day = useQuery({
    queryKey: ["book", date, slot, refreshKey],
    queryFn: () =>
      apiGet<{
        ranking?: object[];
        events?: Record<string, unknown>[];
        STALE_BOOK_totals?: number;
      }>(`/book/${date}?at=${encodeURIComponent(slot)}`),
  });
  const data = day.data?.body.data;
  const ranking = data?.ranking || [];
  const events = (data?.events || []) as Record<string, unknown>[];

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%" }}>
      <PanelTitleStrip
        title={t(lang, "nav.book")}
        dateSlot={`${date} ${slot}`}
        quality={day.data?.body.quality}
        runId={day.data?.body.run_id}
        configHash={day.data?.body.engine_config_hash}
        stageHint={day.data?.body.stage_hint}
        dqFlags={day.data?.body.dq_flags}
      />
      {day.isLoading ? <PanelState lang={lang} kind="loading" /> : null}
      <div style={{ padding: 4, color: "var(--muted)" }}>
        STALE_BOOK {data?.STALE_BOOK_totals ?? "—"}
      </div>
      <div className="ag-theme-alpine" style={{ height: 180 }}>
        <AgGridReact
          rowData={ranking}
          columnDefs={[
            { field: "symbol", width: 90, pinned: "left" },
            { field: "side", width: 70 },
            { field: "severity", width: 90 },
            { field: "z_cr", width: 80 },
          ] as ColDef[]}
          headerHeight={24}
          rowHeight={22}
        />
      </div>
      <strong style={{ padding: "4px 8px" }}>{t(lang, "book.events")}</strong>
      <div className="ag-theme-alpine" style={{ height: 180 }}>
        <AgGridReact
          rowData={events}
          columnDefs={[
            { field: "event_id", width: 90 },
            { field: "ts", width: 160 },
            { field: "symbol", width: 90 },
            { field: "kind", width: 90 },
            { field: "side", width: 70 },
          ] as ColDef[]}
          headerHeight={24}
          rowHeight={22}
          onRowClicked={(e) => setEventId(Number((e.data as { event_id?: number })?.event_id))}
        />
      </div>
      {eventId != null ? <BookEventInspector lang={lang} eventId={eventId} /> : null}
      <DisclaimerFooter lang={lang} />
    </div>
  );
}
