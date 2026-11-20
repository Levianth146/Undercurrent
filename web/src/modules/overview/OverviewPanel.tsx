import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { AgGridReact } from "ag-grid-react";
import type { ColDef } from "ag-grid-community";
import { ModuleRegistry, AllCommunityModule } from "ag-grid-community";
import { apiGet } from "../../api/client";
import { PanelTitleStrip } from "../../components/PanelTitleStrip";
import { PanelState } from "../../components/PanelState";
import { MetricTip } from "../../components/MetricTip";
import { QualityTag } from "../../components/QualityTag";
import { t } from "../../i18n";
import { gridLocaleText, stageLabel } from "../../i18n/labels";
import type { Lang } from "../../state/prefs";
import { AlertsFeed } from "./AlertsFeed";
import { MarketStrip } from "./MarketStrip";
import { buildGridTheme, gridDefaultColDef } from "../../theme/agGridTheme";

ModuleRegistry.registerModules([AllCommunityModule]);

type SessionRow = {
  session_date?: string;
  ssi?: string;
  ingest?: string;
  engine?: string;
  quality?: string;
  complete?: boolean;
};

type DqData = {
  coverage?: { frames_seen?: number; frames?: number; dq_issue_rows?: number };
  latency?: {
    p50?: number | null;
    p95?: number | null;
    p99?: number | null;
    p50_ms?: number | null;
    p95_ms?: number | null;
    p99_ms?: number | null;
  };
  feed_reliability?: {
    disconnects?: number | { length?: number };
    disconnects_during_cont?: number;
    gaps?: number;
    feed_gap_bars?: number;
    conn_events?: number;
    token_renewals?: unknown;
  };
  token_renewals?: number | unknown[] | null;
  issues?: { issue_type?: string; severity?: string; n?: number; count?: number }[];
  quality?: string;
};

function roundMs(v: number | null | undefined): string {
  if (v == null || Number.isNaN(Number(v))) return "—";
  return String(Math.round(Number(v)));
}

export function OverviewPanel({
  lang,
  date,
  slot,
  refreshKey,
  onSelectDate,
}: {
  lang: Lang;
  date: string;
  slot: string;
  refreshKey: number;
  onSelectDate?: (d: string) => void;
}) {
  const theme = useMemo(() => buildGridTheme("quartz"), []);
  const sessions = useQuery({
    queryKey: ["sessions", refreshKey],
    queryFn: () => apiGet<SessionRow[] | { items?: SessionRow[] }>("/sessions"),
  });
  const dq = useQuery({
    queryKey: ["dq", date, refreshKey],
    queryFn: () => apiGet<DqData>(`/dq/${date}`),
  });

  const raw = sessions.data?.body.data;
  const rows: SessionRow[] = Array.isArray(raw)
    ? raw
    : Array.isArray((raw as { items?: SessionRow[] })?.items)
      ? (raw as { items: SessionRow[] }).items
      : [];

  const cols = useMemo<ColDef<SessionRow>[]>(
    () => [
      { field: "session_date", headerName: t(lang, "col.date"), width: 104, minWidth: 96, flex: 1, cellClass: "uc-num" },
      {
        field: "ssi",
        headerName: t(lang, "col.ssi"),
        width: 64,
        minWidth: 56,
        flex: 1,
        valueFormatter: (p) => stageLabel(lang, p.value as string),
      },
      {
        field: "ingest",
        headerName: t(lang, "col.ingest"),
        width: 72,
        minWidth: 64,
        flex: 1,
        valueFormatter: (p) => stageLabel(lang, p.value as string),
      },
      {
        field: "engine",
        headerName: t(lang, "col.engine"),
        width: 72,
        minWidth: 64,
        flex: 1,
        valueFormatter: (p) => stageLabel(lang, p.value as string),
      },
      {
        field: "quality",
        headerName: t(lang, "col.quality"),
        width: 120,
        minWidth: 112,
        flex: 1.2,
        cellRenderer: (p: { value?: string }) => <QualityTag quality={p.value} />,
      },
    ],
    [lang],
  );

  const d = dq.data?.body.data;
  const latency = d?.latency || {};
  const feed = d?.feed_reliability || {};
  const frames = d?.coverage?.frames_seen ?? d?.coverage?.frames;
  const renewalsRaw = d?.token_renewals ?? feed.token_renewals;
  const renewals =
    typeof renewalsRaw === "number"
      ? renewalsRaw
      : Array.isArray(renewalsRaw)
        ? renewalsRaw.length
        : "—";
  const disconnects =
    feed.disconnects_during_cont ??
    (typeof feed.disconnects === "number"
      ? feed.disconnects
      : Array.isArray(feed.disconnects)
        ? feed.disconnects.length
        : feed.conn_events);
  const gaps = feed.feed_gap_bars ?? feed.gaps ?? "—";

  const fmtCount = (n: unknown) => {
    if (n === null || n === undefined || n === "—") return "—";
    const v = typeof n === "number" ? n : Number(n);
    if (!Number.isFinite(v)) return String(n);
    const loc = lang === "en" ? "en-US" : "vi-VN";
    return Math.round(v).toLocaleString(loc);
  };
  const dqTable = [
    { metric: t(lang, "overview.dq.frames"), value: fmtCount(frames) },
    { metric: t(lang, "overview.dq.latencyP50"), value: roundMs(latency.p50_ms ?? latency.p50) },
    { metric: t(lang, "overview.dq.latencyP95"), value: roundMs(latency.p95_ms ?? latency.p95) },
    { metric: t(lang, "overview.dq.latencyP99"), value: roundMs(latency.p99_ms ?? latency.p99) },
    { metric: t(lang, "overview.dq.disconnects"), value: fmtCount(disconnects) },
    { metric: t(lang, "overview.dq.gaps"), value: fmtCount(gaps) },
    { metric: t(lang, "overview.dq.tokenRenewals"), value: fmtCount(renewals) },
  ];
  const issueRows = (d?.issues || []).map((i) => ({
    metric: `${i.issue_type || "—"} (${i.severity || ""})`,
    value: i.count ?? i.n ?? 0,
  }));

  return (
    <div
      className="uc-panel-stack"
      style={{ minWidth: 520 }}
      data-testid="overview-panel"
    >
      <PanelTitleStrip
        lang={lang}
        title={t(lang, "nav.overview")}
        descKey="panel.desc.overview"
        dateSlot={`${date} ${slot}`}
        quality={sessions.data?.body.quality}
        runId={sessions.data?.body.run_id}
        configHash={sessions.data?.body.engine_config_hash}
        stageHint={sessions.data?.body.stage_hint}
        dqFlags={sessions.data?.body.dq_flags}
      />
      <MarketStrip lang={lang} date={date} slot={slot} refreshKey={refreshKey} />
      {sessions.isLoading ? <PanelState lang={lang} kind="loading" /> : null}
      {sessions.isError ? <PanelState lang={lang} kind="error" /> : null}
      <div style={{ display: "flex", flex: 1, minHeight: 0, gap: 12 }}>
        <div style={{ flex: 1, minWidth: 320, display: "flex", flexDirection: "column" }}>
          <div style={{ padding: "2px 8px", fontSize: 11, color: "var(--muted)", fontFamily: "var(--font-ui)" }}>
            {t(lang, "overview.sessions")}
          </div>
          <div className="ag-theme-uc" style={{ height: 220, width: "100%", minWidth: 320 }} data-testid="sessions-grid">
            <AgGridReact<SessionRow>
              theme={theme}
              rowData={rows}
              columnDefs={cols}
              defaultColDef={{ ...gridDefaultColDef, flex: 0 }}
              localeText={gridLocaleText(lang)}
              headerHeight={24}
              rowHeight={22}
              suppressCellFocus
              onFirstDataRendered={(e) => {
                e.api.autoSizeColumns(["quality", "session_date"], false);
              }}
              onRowClicked={(e) => {
                const d0 = e.data?.session_date;
                if (d0 && onSelectDate) onSelectDate(d0);
              }}
            />
          </div>
        </div>
        <div style={{ width: 360, minWidth: 280, borderLeft: "1px solid var(--grid)", overflow: "auto" }}>
          <AlertsFeed lang={lang} date={date} slot={slot} refreshKey={refreshKey} />
        </div>
      </div>
      <div style={{ borderTop: "1px solid var(--grid)", padding: 8 }} data-testid="overview-dq">
        <strong style={{ fontFamily: "var(--font-ui)" }}>
          {t(lang, "overview.dq")}
          <MetricTip lang={lang} tipKey="tip.dqLatency" />
        </strong>
        <table
          style={{
            width: "100%",
            borderCollapse: "collapse",
            marginTop: 4,
          }}
        >
          <thead>
            <tr>
              <th style={{ textAlign: "left", borderBottom: "1px solid var(--grid)", fontFamily: "var(--font-ui)" }}>
                {t(lang, "col.metric")}
              </th>
              <th style={{ textAlign: "right", borderBottom: "1px solid var(--grid)", fontFamily: "var(--font-ui)" }}>
                {t(lang, "col.count")}
              </th>
            </tr>
          </thead>
          <tbody>
            {dqTable.map((r) => (
              <tr key={r.metric}>
                <td style={{ borderBottom: "1px solid var(--grid)", padding: "2px 4px", fontFamily: "var(--font-ui)" }}>
                  {r.metric}
                </td>
                <td
                  style={{
                    borderBottom: "1px solid var(--grid)",
                    padding: "2px 4px",
                    textAlign: "right",
                    fontFamily: "var(--font-mono)",
                  }}
                >
                  {r.value}
                </td>
              </tr>
            ))}
            {issueRows.length ? (
              <tr>
                <td colSpan={2} style={{ paddingTop: 6, color: "var(--muted)", fontFamily: "var(--font-ui)" }}>
                  {t(lang, "overview.dq.issues")}
                </td>
              </tr>
            ) : null}
            {issueRows.map((r) => (
              <tr key={r.metric}>
                <td style={{ borderBottom: "1px solid var(--grid)", padding: "2px 4px", fontFamily: "var(--font-mono)" }}>
                  {r.metric}
                </td>
                <td
                  style={{
                    borderBottom: "1px solid var(--grid)",
                    padding: "2px 4px",
                    textAlign: "right",
                    fontFamily: "var(--font-mono)",
                  }}
                >
                  {r.value}
                </td>
              </tr>
            ))}
            {!dq.data ? (
              <tr>
                <td colSpan={2} style={{ color: "var(--muted)", fontFamily: "var(--font-ui)" }}>
                  {t(lang, "state.noData")}
                </td>
              </tr>
            ) : null}
          </tbody>
        </table>
      </div>
</div>
  );
}
