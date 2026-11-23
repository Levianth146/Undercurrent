import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AgGridReact } from "ag-grid-react";
import type { ColDef } from "ag-grid-community";
import { apiGet } from "../../api/client";
import { t } from "../../i18n";
import { alertTypeLabel, gridLocaleText, severityLabel } from "../../i18n/labels";
import type { Lang } from "../../state/prefs";
import { formatClock } from "../../format/time";
import { buildGridTheme, gridDefaultColDef } from "../../theme/agGridTheme";

export type AlertRow = {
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

type RankRow = {
  symbol?: string;
  class?: string;
  open_alerts?: AlertRow[];
};

const B_KEEP = new Set(["PULL", "WALL"]);

/** Normalize foreign GET payload: API returns a ranking list, or `{ranking|rows}`. */
export function rankingFromForeignData(data: unknown): RankRow[] {
  if (Array.isArray(data)) return data as RankRow[];
  if (data && typeof data === "object") {
    const o = data as { ranking?: RankRow[]; rows?: RankRow[] };
    return o.ranking || o.rows || [];
  }
  return [];
}

/** Build Overview alert rows from foreign ranking + book PULL/WALL alerts. */
export function buildOverviewAlerts(
  foreignData: unknown,
  bookData: { alerts?: AlertRow[]; ranking?: AlertRow[] } | null | undefined,
): AlertRow[] {
  const rows: AlertRow[] = [];
  for (const r of rankingFromForeignData(foreignData)) {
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
  if (bookData?.alerts?.length) {
    for (const a of bookData.alerts) {
      const typ = String(a.alert_type || a.class || a.kind || "").toUpperCase();
      if (B_KEEP.has(typ)) {
        rows.push({ ...a, module: "B", class: typ, alert_type: typ });
      }
    }
  }
  if (bookData?.ranking?.length) {
    for (const r of bookData.ranking) {
      const typ = String(r.alert_type || r.class || r.kind || "").toUpperCase();
      if (B_KEEP.has(typ)) {
        rows.push({
          ...r,
          module: "B",
          class: typ,
          alert_type: typ,
          severity: r.severity || "WARN",
        });
      }
    }
  }
  return rows.sort((a, b) => {
    const ta = a.ts ? Date.parse(a.ts) : 0;
    const tb = b.ts ? Date.parse(b.ts) : 0;
    return tb - ta;
  });
}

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
    queryFn: () => apiGet<unknown>(`/foreign/${date}?at=${encodeURIComponent(slot)}`),
  });
  const book = useQuery({
    queryKey: ["book-alerts", date, slot, refreshKey],
    queryFn: () =>
      apiGet<{ alerts?: AlertRow[]; ranking?: AlertRow[] }>(
        `/book/${date}?at=${encodeURIComponent(slot)}`,
      ),
  });

  const sorted = buildOverviewAlerts(foreign.data?.body.data, book.data?.body.data);
  const filtered =
    severity === "all"
      ? sorted
      : sorted.filter((r) => String(r.severity || "").toUpperCase() === severity.toUpperCase());

  const cols = useMemo<ColDef<AlertRow>[]>(
    () => [
      {
        field: "ts",
        headerName: t(lang, "col.time"),
        width: 72,
        minWidth: 68,
        flex: 0,
        cellClass: "uc-num",
        valueFormatter: (p) => formatClock(p.value as string),
      },
      {
        field: "symbol",
        headerName: t(lang, "col.symbol"),
        width: 64,
        minWidth: 60,
        flex: 0,
      },
      {
        field: "module",
        headerName: t(lang, "col.module"),
        width: 64,
        minWidth: 56,
        flex: 0,
      },
      {
        field: "class",
        headerName: t(lang, "col.type"),
        minWidth: 110,
        width: 130,
        flex: 1,
        valueGetter: (p) => p.data?.class || p.data?.alert_type || p.data?.kind,
        valueFormatter: (p) => alertTypeLabel(lang, p.value as string),
      },
      {
        field: "severity",
        headerName: t(lang, "col.severity"),
        width: 72,
        minWidth: 68,
        flex: 0,
        valueFormatter: (p) => severityLabel(lang, p.value as string),
      },
      {
        field: "value",
        headerName: t(lang, "col.value"),
        width: 88,
        minWidth: 72,
        flex: 0,
        type: "rightAligned",
        cellClass: "uc-num",
        headerClass: "ag-right-aligned-header",
        valueFormatter: (p) => {
          if (p.value == null || p.value === "") return "—";
          const n = Number(p.value);
          if (!Number.isFinite(n)) return String(p.value);
          return n.toLocaleString(lang === "en" ? "en-US" : "vi-VN", {
            maximumFractionDigits: 2,
          });
        },
      },
      {
        field: "threshold",
        headerName: t(lang, "col.threshold"),
        width: 88,
        minWidth: 72,
        flex: 0,
        type: "rightAligned",
        cellClass: "uc-num",
        headerClass: "ag-right-aligned-header",
        valueFormatter: (p) => {
          if (p.value == null || p.value === "") return "—";
          const n = Number(p.value);
          if (!Number.isFinite(n)) return String(p.value);
          return n.toLocaleString(lang === "en" ? "en-US" : "vi-VN", {
            maximumFractionDigits: 2,
          });
        },
      },
    ],
    [lang],
  );

  return (
    <div style={{ padding: 8, display: "flex", flexDirection: "column", flexShrink: 0 }}>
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
        <div
          className="ag-theme-uc"
          style={{ height: 24 + 6 * 22, minHeight: 160, marginTop: 4, width: "100%" }}
          data-testid="alerts-feed"
        >
          <AgGridReact<AlertRow>
            theme={theme}
            rowData={filtered.slice(0, 80)}
            columnDefs={cols}
            defaultColDef={{ ...gridDefaultColDef, flex: 0, resizable: true }}
            localeText={gridLocaleText(lang)}
            headerHeight={24}
            rowHeight={22}
            suppressCellFocus
            suppressHorizontalScroll={false}
            onFirstDataRendered={(e) => {
              // Size to header text (not cell "OK") so Loại / severity stay readable
              e.api.autoSizeColumns(
                ["class", "severity", "module", "symbol", "value", "threshold"],
                false,
              );
            }}
          />
        </div>
      )}
    </div>
  );
}
