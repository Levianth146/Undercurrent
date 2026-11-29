import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AgGridReact } from "ag-grid-react";
import type { ColDef } from "ag-grid-community";
import { apiGet } from "../../api/client";
import { t } from "../../i18n";
import { alertTypeLabel, gridLocaleText, severityLabel } from "../../i18n/labels";
import { severityTone } from "../../components/SeverityTag";
import type { Lang } from "../../state/prefs";
import { formatClock } from "../../format/time";
import { buildGridTheme, gridDefaultColDef } from "../../theme/agGridTheme";
import { PanelState } from "../../components/PanelState";

export type AlertRow = {
  ts?: string;
  started_at?: string;
  symbol?: string;
  module?: string;
  alert_type?: string;
  class?: string;
  severity?: string;
  value?: number | string | null;
  threshold?: number | string | null;
  kind?: string;
  explanation?: Record<string, unknown> | string | null;
  /** Session ΣΔNFV (VND) up to as-of — opposite-sign clause in Diễn giải. */
  session_nfv_vnd?: number | null;
  /** Slot clock HH:MM (HCM) when rendering at a fixed as-of. */
  as_of_hhmm?: string;
  /** API insight sentences (CUSUM run window + mirror wording). */
  explain_vi?: string | null;
  explain_en?: string | null;
};

/** FORMULAS §A10 UI display severity by |signal|/threshold multiple. */
export function severityFromMultiple(m: number): "INFO" | "WARN" | "ALERT" {
  if (m >= 10) return "ALERT";
  if (m >= 3) return "WARN";
  return "INFO";
}

function parseExplanation(row: AlertRow): Record<string, unknown> | null {
  const raw = row.explanation;
  if (typeof raw === "string") {
    try {
      return JSON.parse(raw) as Record<string, unknown>;
    } catch {
      return null;
    }
  }
  return raw && typeof raw === "object" ? raw : null;
}

/** Classification alert types (CUSUM S± vs h). */
function isClassificationAlert(cls: string): boolean {
  const u = cls.toUpperCase();
  return (
    u.includes("ACCUMULATION") ||
    u.includes("DISTRIBUTION") ||
    u.includes("STEALTH") ||
    u.includes("AGGRESSIVE")
  );
}

/**
 * FORMULAS §A10 UI — signal / threshold multiple for display severity.
 * Classification: labelled-side CUSUM / h; spike / other: |zA| / threshold.
 */
export function displayMultiple(row: AlertRow): number | null {
  const ex = parseExplanation(row);
  const cls = String(row.class || row.alert_type || row.kind || "");
  const h =
    ex && typeof ex.h === "number" && ex.h > 0
      ? Number(ex.h)
      : row.threshold != null && Number(row.threshold) > 0
        ? Number(row.threshold)
        : 4;
  if (isClassificationAlert(cls) && ex) {
    const sp = typeof ex.s_pos === "number" ? Number(ex.s_pos) : 0;
    const sn = typeof ex.s_neg === "number" ? Number(ex.s_neg) : 0;
    const u = cls.toUpperCase();
    const s = u.includes("DISTRIBUTION")
      ? sn
      : u.includes("ACCUMULATION")
        ? sp
        : Math.max(Math.abs(sp), Math.abs(sn));
    if (s > 0 && h > 0) return s / h;
  }
  const z =
    ex && typeof ex.z_a === "number"
      ? Number(ex.z_a)
      : row.value != null
        ? Number(row.value)
        : null;
  if (z == null || !Number.isFinite(z) || !(h > 0)) return null;
  return Math.abs(z) / h;
}

/** Prefer API insight sentences; never rebuild on the client. */
export function alertExplainFromApi(lang: Lang, row: AlertRow): string {
  const line = lang === "en" ? row.explain_en : row.explain_vi;
  if (line && String(line).trim()) return String(line);
  return "—";
}

/** Apply §A10 UI severity cut-offs onto a row (display only). */
export function withDisplaySeverity(row: AlertRow): AlertRow {
  const m = displayMultiple(row);
  if (m == null || !Number.isFinite(m)) return row;
  return { ...row, severity: severityFromMultiple(m) };
}

type RankRow = {
  symbol?: string;
  class?: string;
  open_alerts?: AlertRow[];
  session_nfv_vnd?: number;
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
  asOfHhmm?: string,
): AlertRow[] {
  const rows: AlertRow[] = [];
  const stamp = (row: AlertRow): AlertRow =>
    asOfHhmm ? { ...row, as_of_hhmm: asOfHhmm } : row;
  for (const r of rankingFromForeignData(foreignData)) {
    for (const a of r.open_alerts || []) {
      rows.push(
        withDisplaySeverity(
          stamp({
            ...a,
            symbol: r.symbol,
            class: a.alert_type || a.class || r.class,
            module: "A",
            severity: a.severity || "INFO",
            session_nfv_vnd:
              a.session_nfv_vnd ?? r.session_nfv_vnd ?? null,
          }),
        ),
      );
    }
  }
  if (bookData?.alerts?.length) {
    for (const a of bookData.alerts) {
      const typ = String(a.alert_type || a.class || a.kind || "").toUpperCase();
      if (B_KEEP.has(typ)) {
        rows.push(
          withDisplaySeverity(stamp({ ...a, module: "B", class: typ, alert_type: typ })),
        );
      }
    }
  }
  if (bookData?.ranking?.length) {
    for (const r of bookData.ranking) {
      const typ = String(r.alert_type || r.class || r.kind || "").toUpperCase();
      if (B_KEEP.has(typ)) {
        rows.push(
          withDisplaySeverity(
            stamp({
              ...r,
              module: "B",
              class: typ,
              alert_type: typ,
              severity: r.severity || "WARN",
            }),
          ),
        );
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

  const sorted = buildOverviewAlerts(
    foreign.data?.body.data,
    book.data?.body.data,
    slot,
  );
  const filtered =
    severity === "all"
      ? sorted
      : sorted.filter((r) => String(r.severity || "").toUpperCase() === severity.toUpperCase());

  const cols = useMemo<ColDef<AlertRow>[]>(
    () => [
      {
        field: "ts",
        headerName: t(lang, "col.time"),
        width: 88,
        minWidth: 84,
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
        field: "class",
        headerName: t(lang, "col.type"),
        minWidth: 110,
        width: 130,
        flex: 0,
        valueGetter: (p) => p.data?.class || p.data?.alert_type || p.data?.kind,
        valueFormatter: (p) => alertTypeLabel(lang, p.value as string),
      },
      {
        colId: "explain",
        headerName: t(lang, "col.explain"),
        minWidth: 280,
        flex: 1,
        wrapText: true,
        autoHeight: true,
        cellClass: "uc-alert-explain",
        valueGetter: (p) => (p.data ? alertExplainFromApi(lang, p.data) : "—"),
        tooltipValueGetter: (p) => String(p.value ?? ""),
      },
      {
        field: "severity",
        headerName: t(lang, "col.severity"),
        cellClass: (p) => `uc-lv uc-lv-${severityTone(p.value as string, "alert")}`,
        width: 108,
        minWidth: 104,
        flex: 0,
        valueFormatter: (p) => severityLabel(lang, p.value as string, "alert"),
      },
      // Module / bare value / threshold removed — money+price live in Diễn giải.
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
            <option value="INFO">{severityLabel(lang, "INFO", "alert")}</option>
            <option value="WARN">{severityLabel(lang, "WARN", "alert")}</option>
            <option value="ALERT">{severityLabel(lang, "ALERT", "alert")}</option>
            <option value="REJECT">{severityLabel(lang, "REJECT", "gate")}</option>
          </select>
        </label>
      </div>
      {foreign.isLoading || book.isLoading ? (
        <PanelState lang={lang} kind="loading" />
      ) : filtered.length === 0 ? (
        <div style={{ color: "var(--muted)", marginTop: 4, fontFamily: "var(--font-ui)" }}>
          {t(lang, "overview.alertsEmpty")}
        </div>
      ) : (
        <div
          className="ag-theme-uc"
          style={{
            height: 24 + 6 * 44,
            minHeight: 200,
            marginTop: 4,
            width: "100%",
          }}
          data-testid="alerts-feed"
        >
          <AgGridReact<AlertRow>
            theme={theme}
            rowData={filtered.slice(0, 80)}
            columnDefs={cols}
            defaultColDef={{ ...gridDefaultColDef, flex: 0, resizable: true }}
            key={lang} // AG Grid reads localeText only at creation
            localeText={gridLocaleText(lang)}
            suppressCellFocus
            suppressHorizontalScroll={false}
            tooltipShowDelay={200}
            enableBrowserTooltips
            onFirstDataRendered={(e) => {
              e.api.autoSizeColumns(["class", "severity", "symbol"], false);
              e.api.resetRowHeights();
            }}
            onGridSizeChanged={(e) => e.api.resetRowHeights()}
          />
        </div>
      )}
    </div>
  );
}
