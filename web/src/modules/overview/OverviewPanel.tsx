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
import { formatClock } from "../../format/time";
import { AlertsFeed } from "./AlertsFeed";
import { MarketStrip } from "./MarketStrip";
import { OverviewIntradayChart } from "./OverviewIntradayChart";
import { buildGridTheme, gridDefaultColDef } from "../../theme/agGridTheme";
import { fitAgGridToViewport } from "../../utils/fitAgGrid";
import { whenLoaded } from "../../format/pending";

ModuleRegistry.registerModules([AllCommunityModule]);

type SessionRow = {
  session_date?: string;
  ssi?: string;
  ingest?: string;
  engine?: string;
  quality?: string;
  quality_reason?: string;
  complete?: boolean;
};

type DqKpi = {
  frames?: number;
  p50_ms?: number | null;
  p95_ms?: number | null;
  p99_ms?: number | null;
  disconnects?: number;
  feed_gaps?: number;
  token_renewals?: number;
  first_frame_ts?: string | null;
  last_frame_ts?: string | null;
};

type DqData = {
  coverage?: { frames_seen?: number; frames?: number };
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
    token_renewals?: unknown;
    feed_gap_bars?: number;
    total_gap_seconds?: number;
  };
  token_renewals?: number | unknown[] | null;
  quality?: string;
  kpi?: DqKpi;
};

function roundMs(v: number | null | undefined): string {
  if (v == null || Number.isNaN(Number(v))) return "—";
  return String(Math.round(Number(v)));
}

function deriveKpi(d: DqData | null | undefined): DqKpi {
  if (d?.kpi) return d.kpi;
  const lat = d?.latency || {};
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
  return {
    frames: d?.coverage?.frames_seen ?? d?.coverage?.frames ?? 0,
    p50_ms: lat.p50_ms ?? lat.p50 ?? null,
    p95_ms: lat.p95_ms ?? lat.p95 ?? null,
    p99_ms: lat.p99_ms ?? lat.p99 ?? null,
    disconnects: typeof disc === "number" ? disc : 0,
    feed_gaps: feed.feed_gap_bars ?? feed.total_gap_seconds ?? 0,
    token_renewals: renewals,
    first_frame_ts: null,
    last_frame_ts: null,
  };
}

/** @deprecated kept for unit tests that import the one-liner builder */
export function buildDqSummaryLine(lang: Lang, d: DqData | null | undefined, quality?: string): string {
  const kpi = deriveKpi(d);
  const loc = lang === "en" ? "en-US" : "vi-VN";
  const frames = kpi.frames;
  let framesTxt = "—";
  if (frames != null && Number.isFinite(Number(frames))) {
    const n = Number(frames);
    if (lang === "vi" && n >= 1_000_000) {
      framesTxt = `${(n / 1_000_000).toLocaleString(loc, { maximumFractionDigits: 2 })} tr`;
    } else {
      framesTxt = n.toLocaleString(loc);
    }
  }
  const q = quality || d?.quality || "—";
  if (lang === "en") {
    return `DQ: ${q} · ${framesTxt} frames · lag p50/p95 ${roundMs(kpi.p50_ms)}/${roundMs(kpi.p95_ms)} ms · ${kpi.disconnects ?? 0} disconnects · ${kpi.token_renewals ?? 0} token renewals`;
  }
  return `DQ: ${q} · ${framesTxt} khung · trễ p50/p95 ${roundMs(kpi.p50_ms)}/${roundMs(kpi.p95_ms)} ms · ${kpi.disconnects ?? 0} ngắt · ${kpi.token_renewals ?? 0} gia hạn token`;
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
        minWidth: 100,
        flex: 1.1,
        cellClass: "uc-num",
      },
      {
        field: "quality",
        headerName: t(lang, "col.quality"),
        minWidth: 100,
        flex: 1,
        cellRenderer: (p: { value?: string; data?: SessionRow }) => (
          <QualityTag
            quality={p.value}
            lang={lang}
            stageHint={(p.data as { quality_reason?: string } | undefined)?.quality_reason}
          />
        ),
      },
      {
        field: "ssi",
        headerName: t(lang, "col.ssi"),
        minWidth: 64,
        flex: 0.7,
        valueFormatter: (p) => stageLabel(lang, p.value as string),
      },
      {
        field: "ingest",
        headerName: t(lang, "col.ingest"),
        minWidth: 96,
        flex: 0.8,
        valueFormatter: (p) => stageLabel(lang, p.value as string),
      },
      {
        field: "engine",
        headerName: t(lang, "col.engine"),
        minWidth: 80,
        flex: 0.8,
        valueFormatter: (p) => stageLabel(lang, p.value as string),
      },
    ],
    [lang],
  );

  const kpi = deriveKpi(dq.data?.body.data);
  const sessionH = Math.min(24 + 22 * Math.max(rows.length, 1) + 4, 140);
  const loc = lang === "en" ? "en-US" : "vi-VN";
  const kpiItems: { key: string; label: string; value: string; tip?: string }[] = [
    {
      key: "frames",
      label: t(lang, "dq.kpi.frames"),
      value: (kpi.frames ?? 0).toLocaleString(loc),
      tip: t(lang, "dq.kpi.frames.tip"),
    },
    { key: "p50", label: t(lang, "dq.kpi.p50"), value: `${roundMs(kpi.p50_ms)} ms` },
    { key: "p95", label: t(lang, "dq.kpi.p95"), value: `${roundMs(kpi.p95_ms)} ms` },
    { key: "p99", label: t(lang, "dq.kpi.p99"), value: `${roundMs(kpi.p99_ms)} ms` },
    {
      key: "disc",
      label: t(lang, "dq.kpi.disconnects"),
      value: String(kpi.disconnects ?? 0),
    },
    {
      key: "gaps",
      label: t(lang, "dq.kpi.feedGaps"),
      value: String(kpi.feed_gaps ?? 0),
    },
    {
      key: "tok",
      label: t(lang, "dq.kpi.tokenRenewals"),
      value: String(kpi.token_renewals ?? 0),
    },
    {
      key: "ff",
      label: t(lang, "dq.kpi.firstFrame"),
      value: kpi.first_frame_ts ? formatClock(String(kpi.first_frame_ts)) : "—",
    },
    {
      key: "lf",
      label: t(lang, "dq.kpi.lastFrame"),
      value: kpi.last_frame_ts ? formatClock(String(kpi.last_frame_ts)) : "—",
    },
  ];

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
        pending={sessions.isLoading}
      />
      <MarketStrip lang={lang} date={date} slot={slot} refreshKey={refreshKey} />
      {sessions.isLoading ? <PanelState lang={lang} kind="loading" /> : null}
      {sessions.isError ? <PanelState lang={lang} kind="error" /> : null}
      <div data-uc-section="overview-alerts" style={{ width: "100%", flexShrink: 0 }}>
        <AlertsFeed lang={lang} date={date} slot={slot} refreshKey={refreshKey} />
      </div>
      <div
        className="uc-chart-host"
        data-uc-section="overview-vn30-chart"
        style={{ width: "100%", flex: "1 0 260px", minHeight: 260 }}
      >
        <OverviewIntradayChart lang={lang} date={date} slot={slot} refreshKey={refreshKey} />
      </div>
      {/* Row 3 — sessions grid | DQ KPI (paired; fills panel width) */}
      <div
        className="uc-overview-bottom-row"
        data-uc-section="overview-sessions-dq"
        data-testid="overview-sessions-dq"
        style={{
          borderTop: "1px solid var(--grid)",
          paddingTop: 4,
          flexShrink: 0,
          minHeight: Math.max(sessionH + 28, 120),
        }}
      >
        <div style={{ flex: "1 1 50%", minWidth: 0 }}>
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
              loading={sessions.isLoading}
              columnDefs={cols}
              defaultColDef={{ ...gridDefaultColDef, resizable: true }}
              key={lang} // AG Grid reads localeText only at creation
              localeText={gridLocaleText(lang)}
              suppressCellFocus
              domLayout="normal"
              onGridSizeChanged={(e) => fitAgGridToViewport(e.api)}
              onFirstDataRendered={(e) => fitAgGridToViewport(e.api)}
              onRowClicked={(e) => {
                const d0 = e.data?.session_date;
                if (d0 && onSelectDate) onSelectDate(d0);
              }}
            />
          </div>
        </div>
        <button
          type="button"
          className="uc-dq-kpi"
          data-testid="overview-dq"
          title={onOpenDq ? t(lang, "overview.dqOpen") : undefined}
          onClick={() => onOpenDq?.()}
          style={{
            flex: "1 1 50%",
            minWidth: 0,
            textAlign: "left",
            cursor: onOpenDq ? "pointer" : "default",
            maxHeight: "none",
            height: "auto",
          }}
        >
          <strong className="uc-dq-block-title">{t(lang, "dq.kpi.title")}</strong>
          <dl className="uc-dq-kpi-grid">
            {kpiItems.map((it) => (
              <div key={it.key} className="uc-dq-kpi-item" title={it.tip || it.label}>
                <dt>{it.label}</dt>
                <dd className="uc-num">{whenLoaded(lang, dq.isLoading, it.value)}</dd>
              </div>
            ))}
          </dl>
        </button>
      </div>
    </div>
  );
}
