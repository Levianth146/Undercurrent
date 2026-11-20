import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiGet } from "../api/client";
import { getLastRttMs, subscribeRtt } from "../api/timing";
import type { HealthData } from "../api/types";
import { formatMarketTs } from "../format/time";
import { isLiveStale } from "../format/stale";
import { t } from "../i18n";
import type { Lang } from "../state/prefs";

type DqData = { quality?: string };

function Chip({
  label,
  value,
  title,
  testId,
}: {
  label: string;
  value: string;
  title?: string;
  testId?: string;
}) {
  return (
    <span
      title={title || `${label}: ${value}`}
      data-testid={testId}
      style={{
        display: "inline-flex",
        gap: 4,
        maxWidth: 220,
        overflow: "hidden",
        whiteSpace: "nowrap",
        textOverflow: "ellipsis",
        flexShrink: 1,
        minWidth: 0,
      }}
    >
      <span style={{ color: "var(--muted)", fontFamily: "var(--font-ui)" }}>{label}</span>
      <span style={{ fontFamily: "var(--font-mono)" }}>{value}</span>
    </span>
  );
}

export function StatusBar({
  lang,
  date,
  refreshKey,
}: {
  lang: Lang;
  date: string;
  refreshKey: number;
}) {
  const [clock, setClock] = useState(() => formatMarketTs(new Date().toISOString()));
  const [rttMs, setRttMs] = useState(() => getLastRttMs());
  useEffect(() => {
    const id = setInterval(() => setClock(formatMarketTs(new Date().toISOString())), 1000);
    return () => clearInterval(id);
  }, []);
  useEffect(() => subscribeRtt(setRttMs), []);

  const q = useQuery({
    queryKey: ["health", refreshKey],
    queryFn: () => apiGet<HealthData>("/health"),
    refetchInterval: (query) => {
      const mode = query.state.data?.body.mode;
      return mode === "LIVE" ? 10_000 : false;
    },
  });

  const dq = useQuery({
    queryKey: ["status-dq", date, refreshKey],
    queryFn: () => apiGet<DqData>(`/dq/${date}`),
  });

  const body = q.data?.body;
  const data = body?.data;
  const disconnected = q.isError;
  const stale = isLiveStale(body?.mode, body?.data_as_of ?? undefined);
  const hash8 = (data?.engine_config_hash || body?.engine_config_hash || "").slice(0, 8) || "—";
  const neo = data?.neo;
  const ssi = data?.ssi;
  const sessionDq =
    dq.data?.body.quality || dq.data?.body.data?.quality || data?.dq_status || "—";
  const dataTime = body?.data_as_of || neo?.last_frame_ts || null;
  const neoVal = neo?.last_frame_ts
    ? `${formatMarketTs(neo.last_frame_ts)}${neo.frames_today != null ? ` · ${neo.frames_today}` : ""}`
    : "—";
  const ssiVal = ssi?.last_daily_bar_date
    ? `${ssi.last_daily_bar_date}${ssi.missing_vs_calendar != null ? ` · ${ssi.missing_vs_calendar}` : ""}`
    : "—";
  const asOfVal = `${formatMarketTs(dataTime)}${stale ? " STALE" : ""}`;
  const rtt =
    rttMs > 0
      ? `${Math.round(rttMs)} ms`
      : q.data
        ? `${Math.round(q.data.rttMs)} ms`
        : "—";
  const refreshed = q.dataUpdatedAt
    ? formatMarketTs(new Date(q.dataUpdatedAt).toISOString())
    : "—";

  return (
    <footer
      style={{
        height: 22,
        display: "flex",
        alignItems: "center",
        gap: 10,
        padding: "0 8px",
        borderTop: "1px solid var(--grid)",
        background: "var(--panel)",
        fontSize: 11,
        whiteSpace: "nowrap",
        overflow: "hidden",
      }}
      data-testid="status-bar"
    >
      {disconnected ? (
        <span style={{ color: "var(--down)", fontFamily: "var(--font-ui)" }}>
          {t(lang, "status.disconnected")}
        </span>
      ) : null}
      <Chip label={t(lang, "status.mode")} value={body?.mode || "—"} />
      <Chip label={t(lang, "status.neo")} value={neoVal} title={`${t(lang, "status.neo")}: ${neoVal}`} />
      <Chip label={t(lang, "status.ssi")} value={ssiVal} />
      <Chip label={t(lang, "status.asOf")} value={asOfVal} title={t(lang, "status.asOf.full")} />
      <Chip
        label={t(lang, "status.dq")}
        value={String(sessionDq)}
        title={t(lang, "status.dq.full")}
        testId="status-dq"
      />
      <Chip
        label={t(lang, "status.latency")}
        value={rtt}
        title={t(lang, "status.latency.full")}
        testId="status-latency"
      />
      <Chip label={t(lang, "status.hash")} value={hash8} title={data?.engine_config_hash || undefined} />
      <Chip label={t(lang, "status.lastRefresh")} value={refreshed} />
      <span style={{ marginLeft: "auto", fontFamily: "var(--font-mono)", flexShrink: 0 }}>{clock}</span>
      <span
        className="uc-status-disclaimer"
        data-testid="status-disclaimer"
        title={t(lang, "disclaimer.footer")}
      >
        {t(lang, "disclaimer.footer")}
      </span>
    </footer>
  );
}
