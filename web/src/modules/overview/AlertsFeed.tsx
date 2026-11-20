import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { AgGridReact } from "ag-grid-react";
import type { ColDef } from "ag-grid-community";
import { apiGet } from "../../api/client";
import { t } from "../../i18n";
import { classLabel, gridLocaleText, severityLabel } from "../../i18n/labels";
import type { Lang } from "../../state/prefs";
import { formatClock } from "../../format/time";
import { buildGridTheme, gridDefaultColDef } from "../../theme/agGridTheme";

type AlertRow = {
  ts?: string;
  symbol?: string;
  module?: string;
  alert_type?: string;
  class?: string;
  severity?: string;
  value?: number | string | null;
  threshold?: number | string | null;
};

export function AlertsFeed({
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
  const foreign = useQuery({
    queryKey: ["foreign-alerts", date, slot, refreshKey],
    queryFn: () =>
      apiGet<{
        alerts?: AlertRow[];
        ranking?: { symbol?: string; open_alerts?: AlertRow[]; class?: string }[];
      }>(`/foreign/${date}?at=${encodeURIComponent(slot)}`),
  });
  const book = useQuery({
    queryKey: ["book-alerts", date, slot, refreshKey],
    queryFn: () =>
      apiGet<{ alerts?: AlertRow[]; ranking?: AlertRow[] }>(
        `/book/${date}?at=${encodeURIComponent(slot)}`,
      ),
  });

  const rows: AlertRow[] = [];
  const fdata = foreign.data?.body.data;
  if (fdata?.alerts?.length) {
    for (const a of fdata.alerts) rows.push({ ...a, module: "A" });
  } else if (fdata?.ranking) {
    for (const r of fdata.ranking) {
      for (const a of r.open_alerts || []) {
        rows.push({
          ...a,
          symbol: r.symbol,
          class: a.alert_type || r.class,
          module: "A",
        });
      }
    }
  }
  const bdata = book.data?.body.data;
  if (bdata?.alerts?.length) {
    for (const a of bdata.alerts) rows.push({ ...a, module: "B" });
  }

  const cols = useMemo<ColDef<AlertRow>[]>(
    () => [
      {
        field: "ts",
        headerName: t(lang, "col.time"),
        width: 80,
        cellClass: "uc-num",
        valueFormatter: (p) => formatClock(p.value as string),
      },
      { field: "symbol", headerName: t(lang, "col.symbol"), width: 70 },
      { field: "module", headerName: t(lang, "col.module"), width: 70 },
      {
        field: "class",
        headerName: t(lang, "col.type"),
        flex: 1,
        minWidth: 100,
        valueGetter: (p) => p.data?.class || p.data?.alert_type,
        valueFormatter: (p) => classLabel(lang, p.value as string),
        tooltipValueGetter: (p) => String(p.data?.class || p.data?.alert_type || ""),
      },
      {
        field: "severity",
        headerName: t(lang, "col.severity"),
        width: 80,
        valueFormatter: (p) => severityLabel(lang, p.value as string),
      },
      {
        colId: "vs",
        headerName: `${t(lang, "col.value")} / ${t(lang, "col.threshold")}`,
        width: 110,
        cellClass: "uc-num",
        valueGetter: (p) => {
          const v = p.data?.value;
          const th = p.data?.threshold;
          if (v == null && th == null) return "—";
          return `${v ?? "—"} / ${th ?? "—"}`;
        },
      },
    ],
    [lang],
  );

  return (
    <div style={{ padding: 8, height: "100%", display: "flex", flexDirection: "column" }}>
      <strong>{t(lang, "overview.alerts")}</strong>
      {rows.length === 0 ? (
        <div style={{ color: "var(--muted)", marginTop: 4 }}>{t(lang, "overview.alertsEmpty")}</div>
      ) : (
        <div className="ag-theme-uc" style={{ flex: 1, minHeight: 160, marginTop: 4 }}>
          <AgGridReact<AlertRow>
            theme={theme}
            rowData={rows.slice(0, 40)}
            columnDefs={cols}
            defaultColDef={gridDefaultColDef}
            localeText={gridLocaleText(lang)}
            headerHeight={24}
            rowHeight={22}
            suppressCellFocus
          />
        </div>
      )}
    </div>
  );
}
