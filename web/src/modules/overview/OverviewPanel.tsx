import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { AgGridReact } from "ag-grid-react";
import type { ColDef } from "ag-grid-community";
import { ModuleRegistry, AllCommunityModule } from "ag-grid-community";
import { apiGet } from "../../api/client";
import { PanelTitleStrip } from "../../components/PanelTitleStrip";
import { PanelState } from "../../components/PanelState";
import { QualityTag } from "../../components/QualityTag";
import { t } from "../../i18n";
import { gridLocaleText, stageLabel } from "../../i18n/labels";
import type { Lang } from "../../state/prefs";
import { AlertsFeed } from "./AlertsFeed";
import { MarketStrip } from "./MarketStrip";
import { OverviewIntradayChart } from "./OverviewIntradayChart";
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
  coverage?: { frames_seen?: number; frames?: number };
  latency?: {
    p50?: number | null;
    p95?: number | null;
    p50_ms?: number | null;
    p95_ms?: number | null;
  };
  feed_reliability?: {
    disconnects?: number | { length?: number };
    disconnects_during_cont?: number;
    token_renewals?: unknown;
  };
  token_renewals?: number | unknown[] | null;
  quality?: string;
};

function roundMs(v: number | null | undefined): string {
  if (v == null || Number.isNaN(Number(v))) return "—";
  return String(Math.round(Number(v)));
}

/** Compact DQ one-liner, e.g. "DQ: OK · 1,71 tr khung · trễ p50/p95 …" */
export function buildDqSummaryLine(lang: Lang, d: DqData | null | undefined, quality?: string): string {
  const loc = lang === "en" ? "en-US" : "vi-VN";
  const frames = d?.coverage?.frames_seen ?? d?.coverage?.frames;
  let framesTxt = "—";
  if (frames != null && Number.isFinite(Number(frames))) {
    const n = Number(frames);
    if (lang === "vi" && n >= 1_000_000) {
      framesTxt = `${(n / 1_000_000).toLocaleString(loc, { maximumFractionDigits: 2 })} tr`;
    } else {
      framesTxt = n.toLocaleString(loc);
    }
  }
  const lat = d?.latency || {};
  const p50 = roundMs(lat.p50_ms ?? lat.p50);
  const p95 = roundMs(lat.p95_ms ?? lat.p95);
  const feed = d?.feed_reliability || {};
  const disc =
    feed.disconnects_during_cont ??
    (typeof feed.disconnects === "number"
      ? feed.disconnects
      : Array.isArray(feed.disconnects)
        ? feed.disconnects.length
        : 0);
  const renewalsRaw = d?.token_renewals ?? feed.token_renewals;
  const renewals =
    typeof renewalsRaw === "number"
      ? renewalsRaw
      : Array.isArray(renewalsRaw)
        ? renewalsRaw.length
        : 0;
  const q = quality || d?.quality || "—";
  if (lang === "en") {
    return `DQ: ${q} · ${framesTxt} frames · lag p50/p95 ${p50}/${p95} ms · ${disc} disconnects · ${renewals} token renewals`;
  }
  return `DQ: ${q} · ${framesTxt} khung · trễ p50/p95 ${p50}/${p95} ms · ${disc} ngắt · ${renewals} gia hạn token`;
}

export function OverviewPanel({
  lang,
  date,
  slot,
  refreshKey,
  onSelectDate,
  onOpenDq,
}: {
  lang: Lang;
  date: string;
  slot: string;
  refreshKey: number;
  onSelectDate?: (d: string) => void;
  onOpenDq?: () => void;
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
      {
        field: "session_date",
        headerName: t(lang, "col.date"),
        width: 108,
        minWidth: 100,
        cellClass: "uc-num",
      },
      {
        field: "quality",
        headerName: t(lang, "col.quality"),
        width: 118,
        minWidth: 110,
        cellRenderer: (p: { value?: string }) => <QualityTag quality={p.value} />,
      },
      {
        field: "ssi",
        headerName: t(lang, "col.ssi"),
        width: 70,
        minWidth: 64,
        valueFormatter: (p) => stageLabel(lang, p.value as string),
      },
      {
        field: "ingest",
        headerName: t(lang, "col.ingest"),
        width: 86,
        minWidth: 80,
        valueFormatter: (p) => stageLabel(lang, p.value as string),
      },
      {
        field: "engine",
        headerName: t(lang, "col.engine"),
        width: 86,
        minWidth: 80,
        valueFormatter: (p) => stageLabel(lang, p.value as string),
      },
    ],
    [lang],
  );

  const dqLine = buildDqSummaryLine(lang, dq.data?.body.data, dq.data?.body.quality);
  const sessionH = Math.min(24 + 22 * Math.max(rows.length, 1) + 4, 110);

  return (
    <div className="uc-panel-stack" style={{ minWidth: 520 }} data-testid="overview-panel">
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
      {/* Row 1 — market strip */}
      <MarketStrip lang={lang} date={date} slot={slot} refreshKey={refreshKey} />
      {sessions.isLoading ? <PanelState lang={lang} kind="loading" /> : null}
      {sessions.isError ? <PanelState lang={lang} kind="error" /> : null}
      {/* Row 2 — alerts + VN30/foreign chart (fills remaining height) */}
      <div
        className="uc-panel-grow"
        style={{ display: "flex", flex: "1 1 auto", minHeight: 0, gap: 12 }}
      >
        <div
          style={{
            flex: 1.2,
            minWidth: 0,
            minHeight: 0,
            display: "flex",
            flexDirection: "column",
          }}
        >
          <AlertsFeed lang={lang} date={date} slot={slot} refreshKey={refreshKey} />
        </div>
        <div className="uc-chart-host" style={{ flex: 1.4, minWidth: 320, borderLeft: "1px solid var(--grid)" }}>
          <OverviewIntradayChart lang={lang} date={date} slot={slot} refreshKey={refreshKey} />
        </div>
      </div>
      {/* Row 3 — compact sessions + full-width DQ one-liner (no wrap) */}
      <div
        style={{
          borderTop: "1px solid var(--grid)",
          paddingTop: 4,
          display: "flex",
          flexDirection: "column",
          gap: 4,
          flexShrink: 0,
        }}
      >
        <div style={{ minWidth: 0 }}>
          <div
            style={{
              padding: "2px 8px",
              fontSize: 11,
              color: "var(--muted)",
              fontFamily: "var(--font-ui)",
            }}
          >
            {t(lang, "overview.sessions")}
          </div>
          <div
            className="ag-theme-uc"
            style={{ height: sessionH, width: "100%" }}
            data-testid="sessions-grid"
          >
            <AgGridReact<SessionRow>
              theme={theme}
              rowData={rows}
              columnDefs={cols}
              defaultColDef={{ ...gridDefaultColDef, flex: 0, resizable: true }}
              localeText={gridLocaleText(lang)}
              headerHeight={24}
              rowHeight={22}
              suppressCellFocus
              suppressHorizontalScroll={false}
              domLayout="normal"
              onRowClicked={(e) => {
                const d0 = e.data?.session_date;
                if (d0 && onSelectDate) onSelectDate(d0);
              }}
            />
          </div>
        </div>
        <button
          type="button"
          data-testid="overview-dq"
          title={t(lang, "overview.dqOpen")}
          onClick={() => onOpenDq?.()}
          style={{
            width: "100%",
            boxSizing: "border-box",
            textAlign: "left",
            border: "1px solid var(--grid)",
            background: "var(--panel)",
            padding: "6px 10px",
            cursor: "pointer",
            fontFamily: "var(--font-ui)",
            fontSize: 12,
            color: "var(--text)",
            lineHeight: 1.35,
            flexShrink: 0,
            overflow: "visible",
          }}
        >
          <span
            style={{
              fontFamily: "var(--font-mono)",
              fontSize: 12,
              whiteSpace: "nowrap",
              display: "block",
              overflowX: "auto",
              maxWidth: "100%",
            }}
          >
            {dqLine}
          </span>
        </button>
      </div>
    </div>
  );
}
