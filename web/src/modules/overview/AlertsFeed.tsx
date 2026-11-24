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
  explanation?: Record<string, unknown> | string | null;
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

function fmtTy(vnd: number, lang: Lang): string {
  const ty = vnd / 1e9;
  const loc = lang === "en" ? "en-US" : "vi-VN";
  const n = Math.abs(ty).toLocaleString(loc, {
    maximumFractionDigits: ty >= 10 ? 1 : 2,
    minimumFractionDigits: 0,
  });
  return lang === "en" ? `${n}bn VND` : `${n} tỷ`;
}

function fmtPricePct(rRun: number, lang: Lang): string {
  if (!Number.isFinite(rRun) || Math.abs(rRun) < 1e-6) {
    return lang === "en" ? "unchanged" : "đứng yên";
  }
  const pct = (Math.exp(rRun) - 1) * 100;
  const loc = lang === "en" ? "en-US" : "vi-VN";
  const s = Math.abs(pct).toLocaleString(loc, { maximumFractionDigits: 2 });
  return pct > 0 ? `+${s}%` : `−${s}%`;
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
 * Classification: max(S⁺, S⁻) / h; spike / other: |zA| / threshold (default 4).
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
    const s = Math.max(Math.abs(sp), Math.abs(sn));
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

/**
 * Natural sentence — money/price, not bare z.
 * Amount = ΣΔNFV over alert window; multiple = |zA| vs robust baseline scale (§A3).
 * "<Mã>: khối ngoại <mua/bán> ròng <X tỷ> trong <N phút>, gấp ~<k> lần bình thường; giá <…>"
 */
export function alertExplainLine(lang: Lang, row: AlertRow): string {
  const loc = lang === "en" ? "en-US" : "vi-VN";
  const cls = String(row.class || row.alert_type || row.kind || "").toUpperCase();
  const ex = parseExplanation(row);
  const sym = row.symbol || "?";

  const zA =
    ex && typeof ex.z_a === "number"
      ? Number(ex.z_a)
      : null;
  // Amount: window ΣΔNFV (preferred) else last-bar ΔNFV
  const dnfv =
    ex && typeof ex.window_dnfv_vnd === "number"
      ? Number(ex.window_dnfv_vnd)
      : ex && typeof ex.dnfv_vnd === "number"
        ? Number(ex.dnfv_vnd)
        : ex && typeof ex.delta_nfv === "number"
          ? Number(ex.delta_nfv)
          : null;
  const rRun = ex && typeof ex.r_run === "number" ? Number(ex.r_run) : 0;
  const direction = String(ex?.direction || "").toUpperCase();
  const nMin =
    ex && typeof ex.window_min === "number"
      ? Number(ex.window_min)
      : ex && typeof ex.n_bars === "number"
        ? Number(ex.n_bars)
        : null;

  // Multiple vs robust baseline scale used by zA (§A3): |zA| itself
  if (zA != null && Number.isFinite(zA)) {
    const sell =
      direction === "SELL" ||
      cls.includes("DISTRIBUTION") ||
      (dnfv != null && dnfv < 0) ||
      zA < 0;
    const k = Math.abs(zA);
    const kStr = k.toLocaleString(loc, { maximumFractionDigits: 1 });
    const money = dnfv != null ? fmtTy(Math.abs(dnfv), lang) : null;
    const price = fmtPricePct(rRun, lang);
    const mins =
      nMin != null && nMin > 0
        ? lang === "en"
          ? `${nMin} min`
          : `${nMin} phút`
        : lang === "en"
          ? "the signal run"
          : "đợt tín hiệu";

    if (lang === "en") {
      const side = sell ? "net sold" : "net bought";
      const mon = money ? ` ${money}` : "";
      return `${sym}: foreign ${side}${mon} over ${mins}, ~${kStr}× usual; price ${price}`;
    }
    const side = sell ? "bán" : "mua";
    const mon = money ? ` ${money}` : "";
    return `${sym}: khối ngoại ${side} ròng${mon} trong ${mins}, gấp ~${kStr} lần bình thường; giá ${price}`;
  }

  if (ex && (ex.net_cancel != null || ex.qty != null)) {
    const qty = Number(ex.net_cancel ?? ex.qty);
    if (Number.isFinite(qty)) {
      const q = qty.toLocaleString(loc);
      return lang === "en"
        ? `${sym}: pulled ${q} sh (book PULL)`
        : `${sym}: kéo ${q} cp (PULL sổ lệnh)`;
    }
  }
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
      rows.push(
        withDisplaySeverity({
          ...a,
          symbol: r.symbol,
          class: a.alert_type || a.class || r.class,
          module: "A",
          severity: a.severity || "INFO",
        }),
      );
    }
  }
  if (bookData?.alerts?.length) {
    for (const a of bookData.alerts) {
      const typ = String(a.alert_type || a.class || a.kind || "").toUpperCase();
      if (B_KEEP.has(typ)) {
        rows.push(withDisplaySeverity({ ...a, module: "B", class: typ, alert_type: typ }));
      }
    }
  }
  if (bookData?.ranking?.length) {
    for (const r of bookData.ranking) {
      const typ = String(r.alert_type || r.class || r.kind || "").toUpperCase();
      if (B_KEEP.has(typ)) {
        rows.push(
          withDisplaySeverity({
            ...r,
            module: "B",
            class: typ,
            alert_type: typ,
            severity: r.severity || "WARN",
          }),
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
        minWidth: 320,
        flex: 1,
        valueGetter: (p) => (p.data ? alertExplainLine(lang, p.data) : "—"),
        tooltipValueGetter: (p) => String(p.value ?? ""),
      },
      {
        field: "severity",
        headerName: t(lang, "col.severity"),
        width: 72,
        minWidth: 68,
        flex: 0,
        valueFormatter: (p) => severityLabel(lang, p.value as string),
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
              e.api.autoSizeColumns(["class", "severity", "symbol", "explain"], false);
            }}
          />
        </div>
      )}
    </div>
  );
}
