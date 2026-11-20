import { useMemo, useState } from "react";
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
  kind?: string;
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
  const [severity, setSeverity] = useState<string>("all");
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
      apiGet<{ alerts?: AlertRow[]; events?: AlertRow[]; ranking?: AlertRow[] }>(
        `/book/${date}?at=${encodeURIComponent(slot)}`,
      ),
  });

  const rows: AlertRow[] = [];
  const fdata = foreign.data?.body.data;
  // Always include ranking open_alerts (INFO warmup-capped A alerts)
  if (fdata?.ranking) {
    for (const r of fdata.ranking) {
      for (const a of r.open_alerts || []) {
        rows.push({
          ...a,
          symbol: r.symbol,
          class: a.alert_type || a.class || r.class,
          module: "A",
          severity: a.severity || "INFO",
        });
      }
    }
  }
  if (fdata?.alerts?.length) {
    for (const a of fdata.alerts) {
      rows.push({ ...a, module: a.module || "A" });
    }
  }
  const bdata = book.data?.body.data;
  if (bdata?.alerts?.length) {
    for (const a of bdata.alerts) rows.push({ ...a, module: "B" });
  }
  // Module B events as blotter-style alerts when no dedicated alerts array
  if (bdata?.events?.length) {
    for (const e of bdata.events.slice(0, 40)) {
      rows.push({
        ts: e.ts,
        symbol: e.symbol,
        module: "B",
        alert_type: e.kind || e.alert_type,
        class: e.kind || e.class,
        severity: e.severity || "INFO",
        kind: e.kind,
      });
    }
  }
  if (bdata?.ranking?.length) {
    for (const r of bdata.ranking) {
      if (r.severity || r.alert_type) {
        rows.push({
          ...r,
          module: "B",
          class: r.alert_type || r.class,
          severity: r.severity || "WARN",
        });
      }
    }
  }

  const filtered =
    severity === "all"
      ? rows
      : rows.filter((r) => String(r.severity || "").toUpperCase() === severity.toUpperCase());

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
        valueGetter: (p) => p.data?.class || p.data?.alert_type || p.data?.kind,
        valueFormatter: (p) => {
          const code = String(p.value || "");
          if (code.startsWith("STEALTH") || code.startsWith("AGGRESSIVE")) {
            return classLabel(lang, code);
          }
          return code.replaceAll("_", " ") || "—";
        },
        tooltipValueGetter: (p) =>
          String(p.data?.class || p.data?.alert_type || p.data?.kind || ""),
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
      <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
        <strong style={{ fontFamily: "var(--font-ui)" }}>{t(lang, "overview.alerts")}</strong>
        <label style={{ fontFamily: "var(--font-ui)", fontSize: 11, color: "var(--muted)" }}>
          {t(lang, "overview.severityFilter")}{" "}
          <select
            value={severity}
            onChange={(e) => setSeverity(e.target.value)}
            data-testid="alert-severity-filter"
          >
            <option value="all">{t(lang, "overview.severity.all")}</option>
            <option value="INFO">INFO</option>
            <option value="WARN">WARN</option>
            <option value="ALERT">ALERT</option>
            <option value="REJECT">REJECT</option>
          </select>
        </label>
      </div>
      {filtered.length === 0 ? (
        <div style={{ color: "var(--muted)", marginTop: 4, fontFamily: "var(--font-ui)" }}>
          {t(lang, "overview.alertsEmpty")}
        </div>
      ) : (
        <div className="ag-theme-uc" style={{ flex: 1, minHeight: 160, marginTop: 4 }}>
          <AgGridReact<AlertRow>
            theme={theme}
            rowData={filtered.slice(0, 80)}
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
