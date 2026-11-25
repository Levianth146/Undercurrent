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
    // FORMULAS §A6/§A10 UI — labelled-side CUSUM only (not max(S+,S−))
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

/** §A3 robust scale floor for ΔNFV (VND) — same floor used when forming zA. */
const Z_A_FLOOR_VND = 50_000_000;

/**
 * FORMULAS §A6 UI — direction from class (CUSUM leg); amount from run ΣΔNFV.
 * Never flip buy/sell from a short-window sign. Disagreement → explicit clause.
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
  const sPos = ex && typeof ex.s_pos === "number" ? Number(ex.s_pos) : 0;
  const sNeg = ex && typeof ex.s_neg === "number" ? Number(ex.s_neg) : 0;
  const sMax = Math.max(Math.abs(sPos), Math.abs(sNeg));
  const classification = isClassificationAlert(cls);

  // r19a9 B: amount = signed window ΣΔNFV; verb follows amount sign, never the label.
  let dnfv: number | null =
    ex && typeof ex.run_dnfv_vnd === "number"
      ? Number(ex.run_dnfv_vnd)
      : ex && typeof ex.window_dnfv_vnd === "number"
        ? Number(ex.window_dnfv_vnd)
        : null;
  const lastBar =
    ex && typeof ex.dnfv_vnd === "number"
      ? Number(ex.dnfv_vnd)
      : ex && typeof ex.delta_nfv === "number"
        ? Number(ex.delta_nfv)
        : null;
  if (
    dnfv == null &&
    lastBar != null &&
    !(classification && sMax >= 3 && Math.abs(lastBar) < 0.25 * sMax * Z_A_FLOOR_VND)
  ) {
    dnfv = lastBar;
  }
  // Invent from dominant CUSUM leg (sign), not class label
  if (
    classification &&
    sMax >= 3 &&
    (dnfv == null || Math.abs(dnfv) < 0.25 * sMax * Z_A_FLOOR_VND)
  ) {
    const sign = sNeg > sPos ? -1 : 1;
    dnfv = sign * sMax * Z_A_FLOOR_VND;
  }

  const buy = dnfv != null ? dnfv > 0 : sPos > sNeg;
  const h =
    ex && typeof ex.h === "number" && ex.h > 0
      ? Number(ex.h)
      : row.threshold != null && Number(row.threshold) > 0
        ? Number(row.threshold)
        : 4;
  const cusum = classification
    ? cls.includes("DISTRIBUTION")
      ? sNeg || sMax
      : cls.includes("ACCUMULATION")
        ? sPos || sMax
        : sMax
    : Math.abs(zA ?? sMax);

  // CUSUM run length (run start → alert bar) — never slot − alert time
  const nMin: number | null =
    ex && typeof ex.window_min === "number" && Number(ex.window_min) > 0
      ? Number(ex.window_min)
      : ex && typeof ex.n_bars === "number" && Number(ex.n_bars) > 0
        ? Number(ex.n_bars)
        : null;

  if (cusum > 0 && Number.isFinite(cusum)) {
    const cusumStr = cusum.toLocaleString(loc, { maximumFractionDigits: 1 });
    const hStr = h.toLocaleString(loc, { maximumFractionDigits: 0 });
    const money = dnfv != null ? fmtTy(Math.abs(dnfv), lang) : null;
    const mins =
      nMin != null && nMin > 0
        ? lang === "en"
          ? `over the last ${nMin} min`
          : `trong ${nMin} phút qua`
        : lang === "en"
          ? "over the signal window"
          : "trong cửa sổ tín hiệu";

    const sessRaw =
      ex && typeof ex.session_nfv_vnd === "number"
        ? Number(ex.session_nfv_vnd)
        : typeof row.session_nfv_vnd === "number"
          ? Number(row.session_nfv_vnd)
          : null;
    const opposite =
      dnfv != null &&
      sessRaw != null &&
      dnfv !== 0 &&
      sessRaw !== 0 &&
      dnfv > 0 !== sessRaw > 0;

    if (lang === "en") {
      if (money == null) {
        return `${sym}: CUSUM ${cusumStr} (threshold ${hStr})`;
      }
      const side = buy ? "net bought" : "net sold";
      let line = `${sym}: foreign ${side} ${money} ${mins}; CUSUM ${cusumStr} (threshold ${hStr})`;
      if (opposite && sessRaw != null) {
        const opp = sessRaw > 0 ? "bought" : "sold";
        line += `; session so far net ${opp} ${fmtTy(Math.abs(sessRaw), lang)}`;
      }
      return line;
    }
    if (money == null) {
      return `${sym}: tín hiệu CUSUM ${cusumStr} (ngưỡng ${hStr})`;
    }
    const side = buy ? "mua" : "bán";
    let line = `${sym}: khối ngoại ${side} ròng ${money} ${mins}; CUSUM ${cusumStr} (ngưỡng ${hStr})`;
    if (opposite && sessRaw != null) {
      const opp = sessRaw > 0 ? "mua" : "bán";
      line += `; cả phiên đến lúc này ${opp} ròng ${fmtTy(Math.abs(sessRaw), lang)}`;
    }
    return line;
  }

  if (ex && (ex.net_cancel != null || ex.qty != null)) {
    const qty = Number(ex.net_cancel ?? ex.qty);
    if (Number.isFinite(qty)) {
      const q = qty.toLocaleString(loc);
      return lang === "en"
        ? `${sym}: pulled ${q} sh (book pull)`
        : `${sym}: rút ${q} cp (sổ lệnh)`;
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
