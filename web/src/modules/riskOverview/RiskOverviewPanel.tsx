import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { AgGridReact } from "ag-grid-react";
import type { ColDef } from "ag-grid-community";
import { apiGet } from "../../api/client";
import { PanelTitleStrip } from "../../components/PanelTitleStrip";
import { PanelState } from "../../components/PanelState";
import { formatClockHm } from "../../format/time";
import { formatPct } from "../../format/pct";
import { formatQty } from "../../format/qty";
import { formatVnd } from "../../format/vnd";
import { t } from "../../i18n";
import { alertTypeLabel, gridLocaleText, reasonLabel, severityLabel } from "../../i18n/labels";
import type { Lang } from "../../state/prefs";
import { severityTone } from "../../components/SeverityTag";
import { useAppMode } from "../../state/appMode";
import { buildGridTheme, gridDefaultColDef } from "../../theme/agGridTheme";

type WeightRow = {
  symbol: string;
  qty: number;
  qty_settled: number;
  unsettled_qty: number;
  sellable_qty: number;
  weight: number | null;
  level: "OK" | "WARN" | "REJECT" | "UNKNOWN";
};
type RejectRow = {
  as_of: string;
  symbol: string;
  side: string;
  notional_vnd: string | null;
  quantity: number | null;
  reject_checks: string[];
};
type AlertRow = {
  ts: string;
  symbol: string;
  module: "A" | "B";
  alert_type: string;
  severity: string;
};
type SettleRow = { symbol: string; side: string; qty: number; settle_on: string };
type RiskOverview = {
  limits: { weight: { warn: number; reject: number } };
  weights: WeightRow[];
  pretrade_rejects: RejectRow[];
  alerts: AlertRow[];
  cash: { cash_vnd: string; nav_vnd: string; buy_reserve_vnd: string; available_vnd: string };
  settlement: SettleRow[];
};

function Section({
  title,
  note,
  subtitle,
  testId,
  children,
}: {
  title: string;
  note?: string;
  /** A line under the title: what the section covers. */
  subtitle?: string;
  testId: string;
  children: React.ReactNode;
}) {
  return (
    <section className="uc-risk-section" data-testid={testId} data-uc-section={testId}>
      <header className="uc-risk-section-head">
        <strong>{title}</strong>
        {note ? <span className="uc-muted">{note}</span> : null}
      </header>
      {subtitle ? (
        <p className="uc-risk-subtitle uc-muted" data-testid={`${testId}-subtitle`}>
          {subtitle}
        </p>
      ) : null}
      <div className="uc-risk-section-body">{children}</div>
    </section>
  );
}

/** Risk workspace landing: read-only limits, pre-trade rejects, A/B on holdings, cash/T+2. */
export function RiskOverviewPanel({
  lang,
  date,
  slot,
  refreshKey,
  onOpenSymbol,
}: {
  lang: Lang;
  date: string;
  slot: string;
  refreshKey: number;
  onOpenSymbol: (module: "foreign" | "book", symbol: string) => void;
}) {
  const theme = useMemo(() => buildGridTheme("quartz"), []);
  const q = useQuery({
    queryKey: ["risk-overview", date, slot, refreshKey],
    queryFn: () =>
      apiGet<RiskOverview>(`/risk/overview?date=${date}&at=${encodeURIComponent(slot)}`),
  });
  const data = q.data?.body.data;
  const { known, publicReadonly } = useAppMode();
  // The public database has no pre-trade audit rows, so an empty list there says nothing
  // about whether any check was rejected.
  const rejectsNotExported = known && publicReadonly && data?.pretrade_rejects.length === 0;
  const cap = data?.limits.weight;

  const weightCols = useMemo<ColDef<WeightRow>[]>(
    () => [
      { field: "symbol", headerName: t(lang, "col.symbol"), width: 72 },
      {
        field: "weight",
        headerName: t(lang, "risk.weight"),
        width: 92,
        type: "rightAligned",
        cellClass: "uc-num",
        valueFormatter: (p) => formatPct(p.value as number | null, lang, { asFraction: true, digits: 1 }),
      },
      {
        field: "level",
        headerName: t(lang, "risk.limitState"),
        flex: 1,
        minWidth: 110,
        valueFormatter: (p) => t(lang, `risk.level.${String(p.value)}`),
        cellClass: (p) =>
          p.value === "WARN" || p.value === "REJECT"
            ? `uc-lv uc-lv-${severityTone(p.value as string)}`
            : "",
      },
      {
        field: "qty",
        headerName: t(lang, "col.qty"),
        width: 96,
        type: "rightAligned",
        cellClass: "uc-num",
        valueFormatter: (p) => formatQty(p.value as number, lang),
      },
    ],
    [lang],
  );

  const rejectCols = useMemo<ColDef<RejectRow>[]>(
    () => [
      {
        field: "as_of",
        headerName: t(lang, "risk.time"),
        width: 60,
        valueFormatter: (p) => formatClockHm(p.value as string),
      },
      { field: "symbol", headerName: t(lang, "col.symbol"), width: 56 },
      {
        field: "side",
        headerName: t(lang, "col.side"),
        width: 60,
        valueFormatter: (p) => t(lang, `order.side.${String(p.value || "").toUpperCase()}`),
      },
      {
        colId: "size",
        headerName: t(lang, "risk.size"),
        width: 100,
        type: "rightAligned",
        cellClass: "uc-num",
        valueGetter: (p) =>
          p.data?.notional_vnd
            ? formatVnd(p.data.notional_vnd, lang)
            : p.data?.quantity != null
              ? `${formatQty(p.data.quantity, lang)} ${t(lang, "unit.shares")}`
              : "—",
      },
      {
        field: "reject_checks",
        headerName: t(lang, "risk.rejectReason"),
        flex: 1,
        minWidth: 140,
        wrapText: true,
        autoHeight: true,
        cellClass: "uc-cell-wrap",
        valueFormatter: (p) =>
          ((p.value as string[]) || []).map((c) => reasonLabel(lang, c)).join("; ") || "—",
        tooltipValueGetter: (p) =>
          ((p.value as string[]) || []).map((c) => reasonLabel(lang, c)).join("; "),
      },
    ],
    [lang],
  );

  const alertCols = useMemo<ColDef<AlertRow>[]>(
    () => [
      {
        field: "ts",
        headerName: t(lang, "risk.time"),
        width: 56,
        valueFormatter: (p) => formatClockHm(p.value as string),
      },
      { field: "symbol", headerName: t(lang, "col.symbol"), width: 56 },
      {
        field: "module",
        headerName: t(lang, "risk.module"),
        width: 108,
        valueFormatter: (p) => t(lang, `risk.alertModule.${String(p.value)}`),
      },
      {
        field: "alert_type",
        headerName: t(lang, "risk.alertType"),
        flex: 1,
        minWidth: 128,
        valueFormatter: (p) => alertTypeLabel(lang, p.value as string),
      },
      {
        field: "severity",
        headerName: t(lang, "risk.severity"),
        width: 104,
        cellClass: (p) => `uc-lv uc-lv-${severityTone(p.value as string, "alert")}`,
        valueFormatter: (p) => severityLabel(lang, p.value as string, "alert"),
      },
    ],
    [lang],
  );

  const settleCols = useMemo<ColDef<WeightRow>[]>(
    () => [
      { field: "symbol", headerName: t(lang, "col.symbol"), width: 72 },
      {
        field: "sellable_qty",
        headerName: t(lang, "risk.sellable"),
        flex: 1,
        type: "rightAligned",
        cellClass: "uc-num",
        valueFormatter: (p) => formatQty(p.value as number, lang),
      },
      {
        field: "unsettled_qty",
        headerName: t(lang, "risk.unsettled"),
        flex: 1,
        type: "rightAligned",
        cellClass: "uc-num",
        valueFormatter: (p) => formatQty(p.value as number, lang),
      },
    ],
    [lang],
  );

  const grid = <T,>(
    testId: string,
    rows: T[],
    cols: ColDef<T>[],
    rowId: (r: T, i: number) => string,
    onRow?: (r: T) => void,
  ) => (
    <div className="ag-theme-uc uc-risk-grid" data-testid={testId}>
      <AgGridReact<T>
        theme={theme}
        rowData={rows}
        columnDefs={cols}
        defaultColDef={gridDefaultColDef}
        key={lang} // AG Grid reads localeText only at creation
        localeText={gridLocaleText(lang)}
        getRowId={(p) => rowId(p.data, p.data ? rows.indexOf(p.data) : 0)}
        onRowClicked={onRow ? (e) => e.data && onRow(e.data) : undefined}
      />
    </div>
  );

  const capNote = cap
    ? t(lang, "risk.capNote")
        .replace("{warn}", formatPct(cap.warn, lang, { asFraction: true, digits: 0 }))
        .replace("{reject}", formatPct(cap.reject, lang, { asFraction: true, digits: 0 }))
    : undefined;
  const pending = (data?.settlement || []).length;

  return (
    <div className="uc-panel uc-panel-split" data-testid="risk-overview-panel">
      <PanelTitleStrip
        lang={lang}
        title={t(lang, "nav.riskOverview")}
        descKey="panel.desc.riskOverview"
        dateSlot={`${date} · ${slot}`}
        quality={q.data?.body.quality}
        configHash={q.data?.body.engine_config_hash}
        pending={q.isLoading}
      />
      {q.isLoading ? <PanelState lang={lang} kind="loading" /> : null}
      {q.isError ? <PanelState lang={lang} kind="error" /> : null}
      {data ? (
        <div className="uc-risk-layout">
          <Section
            testId="risk-limits"
            title={t(lang, "risk.limits")}
            note={capNote}
            subtitle={t(lang, "risk.limits.scope")}
          >
            {grid("risk-limits-grid", data.weights, weightCols, (r) => r.symbol)}
          </Section>
          <Section
            testId="risk-rejects"
            title={t(lang, "risk.rejects")}
            note={rejectsNotExported ? undefined : `${data.pretrade_rejects.length}`}
          >
            {rejectsNotExported ? (
              <div className="uc-muted uc-risk-empty-note" data-testid="risk-rejects-public-note">
                {t(lang, "public.notExported")}
              </div>
            ) : (
              grid(
                "risk-rejects-grid",
                data.pretrade_rejects,
                rejectCols,
                (r, i) => `${r.as_of}-${r.symbol}-${i}`,
              )
            )}
          </Section>
          <Section
            testId="risk-alerts"
            title={t(lang, "risk.alerts")}
            note={`${data.alerts.length}`}
          >
            {grid(
              "risk-alerts-grid",
              data.alerts,
              alertCols,
              (r, i) => `${r.ts}-${r.symbol}-${r.module}-${i}`,
              (r) => onOpenSymbol(r.module === "A" ? "foreign" : "book", r.symbol),
            )}
          </Section>
          <Section testId="risk-cash" title={t(lang, "risk.cash")}>
            <dl className="uc-risk-kv" data-testid="risk-cash-kv">
              <dt>{t(lang, "risk.cashVnd")}</dt>
              <dd className="uc-num">{formatVnd(data.cash.cash_vnd, lang)}</dd>
              <dt>{t(lang, "risk.buyReserve")}</dt>
              <dd className="uc-num">{formatVnd(data.cash.buy_reserve_vnd, lang)}</dd>
              <dt>{t(lang, "risk.available")}</dt>
              <dd className="uc-num">{formatVnd(data.cash.available_vnd, lang)}</dd>
              <dt>{t(lang, "risk.pendingSettle")}</dt>
              <dd className="uc-num">
                {pending
                  ? data.settlement
                      .map(
                        (s) =>
                          `${s.symbol} ${formatQty(s.qty, lang)} → ${s.settle_on.slice(8, 10)}/${s.settle_on.slice(5, 7)}`,
                      )
                      .join("; ")
                  : t(lang, "risk.noPendingSettle")}
              </dd>
            </dl>
            {grid("risk-settle-grid", data.weights, settleCols, (r) => r.symbol)}
          </Section>
        </div>
      ) : null}
    </div>
  );
}
