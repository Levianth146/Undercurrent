import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AgGridReact } from "ag-grid-react";
import type { ColDef } from "ag-grid-community";
import { apiGet } from "../../api/client";
import { t } from "../../i18n";
import { alertTypeLabel, gridLocaleText, severityLabel } from "../../i18n/labels";
import type { Lang } from "../../state/prefs";
import { formatClock } from "../../format/time";
import { formatPct } from "../../format/pct";
import { formatQty } from "../../format/qty";
import { formatVnd } from "../../format/vnd";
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

function fmtVs(v: unknown, th: unknown, lang: Lang): string {
  const fmtOne = (x: unknown): string => {
    if (x === null || x === undefined || x === "") return "—";
    const n = typeof x === "number" ? x : Number(x);
    if (!Number.isFinite(n)) return String(x);
    if (Math.abs(n) <= 1.5) return formatPct(n, lang, { asFraction: true });
    if (Math.abs(n) >= 1000) return formatVnd(n, lang);
    return formatQty(n, lang);
  };
  if (v == null && th == null) return "—";
  return `${fmtOne(v)} / ${fmtOne(th)}`;
}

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
        width: 80,
        cellClass: "uc-num",
        valueFormatter: (p) => formatClock(p.value as string),
      },
      { field: "symbol", headerName: t(lang, "col.symbol"), width: 70 },
      { field: "module", headerName: t(lang, "col.module"), width: 70 },
      {
        field: "class",
        headerName: t(lang, "col.type"),
        flex: 1.4,
        minWidth: 160,
        width: 180,
        valueGetter: (p) => p.data?.class || p.data?.alert_type || p.data?.kind,
        valueFormatter: (p) => alertTypeLabel(lang, p.value as string),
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
        width: 140,
        cellClass: "uc-num",
        valueGetter: (p) => fmtVs(p.data?.value, p.data?.threshold, lang),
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
        <div
          className="ag-theme-uc"
          style={{ flex: 1, minHeight: 160, marginTop: 4 }}
          data-testid="alerts-feed"
        >
          <AgGridReact<AlertRow>
            theme={theme}
            rowData={filtered.slice(0, 80)}
            columnDefs={cols}
            defaultColDef={gridDefaultColDef}
            localeText={gridLocaleText(lang)}
            headerHeight={24}
            rowHeight={22}
            suppressCellFocus
            onFirstDataRendered={(e) => {
              e.api.autoSizeColumns(["class", "severity"], false);
            }}
          />
        </div>
      )}
    </div>
  );
}
