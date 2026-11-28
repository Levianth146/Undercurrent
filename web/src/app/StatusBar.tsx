import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiGet } from "../api/client";
import { getLastRttMs, subscribeRtt } from "../api/timing";
import type { HealthData } from "../api/types";
import { formatClock, formatMarketTs } from "../format/time";
import { isLiveStale } from "../format/stale";
import { t } from "../i18n";
import type { Lang } from "../state/prefs";
import { whenLoaded } from "../format/pending";

type DqData = {
  quality?: string;
  coverage?: { frames_seen?: number; frames?: number };
  frames?: number;
};

/** Primary chip: never truncates (flex-shrink: 0). */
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
      className="uc-status-chip"
      title={title || `${label}: ${value}`}
      data-testid={testId}
    >
      <span className="uc-status-chip-label">{label}</span>
      <span className="uc-status-chip-value">{value}</span>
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
  const dqBody = dq.data?.body;
  const dqData = dqBody?.data;
  const sessionDq =
    dqBody?.quality || dqData?.quality || data?.dq_status || "—";
  // Selected session frames (not latest-complete / last ingested day).
  const sessionFrames =
    dqData?.coverage?.frames_seen ??
    dqData?.coverage?.frames ??
    dqData?.frames ??
    null;
  const dataTime = body?.data_as_of || neo?.last_frame_ts || null;
  // Compact primary values — never ellipsis these
  const neoVal =
    sessionFrames != null
      ? Number(sessionFrames).toLocaleString(lang === "en" ? "en-US" : "vi-VN")
      : neo?.last_frame_ts
        ? formatClock(neo.last_frame_ts)
        : "—";
  const ssiVal = ssi?.last_daily_bar_date
    ? String(ssi.last_daily_bar_date).slice(5) // MM-DD
    : "—";
  const asOfVal = `${formatClock(dataTime)}${stale ? " STALE" : ""}`;
  const rtt =
    rttMs > 0
      ? `${Math.round(rttMs)} ms`
      : q.data
        ? `${Math.round(q.data.rttMs)} ms`
        : "—";
  const refreshed = q.dataUpdatedAt
    ? formatClock(new Date(q.dataUpdatedAt).toISOString())
    : "—";
  const neoTitle =
    sessionFrames != null
      ? `${t(lang, "status.neo.tip")}: ${date} · ${Number(sessionFrames).toLocaleString(
          lang === "en" ? "en-US" : "vi-VN",
        )}`
      : neo?.last_frame_ts
        ? `${t(lang, "status.neo")}: ${formatMarketTs(neo.last_frame_ts)}`
        : t(lang, "status.neo.tip");
  const ssiTitle = ssi?.last_daily_bar_date
    ? `${t(lang, "status.ssi")}: ${ssi.last_daily_bar_date}${
        ssi.missing_vs_calendar != null ? ` · missing ${ssi.missing_vs_calendar}` : ""
      }`
    : t(lang, "status.ssi");

  const health = (text: string) => whenLoaded(lang, q.isLoading, text);

  return (
    <footer className="uc-status-bar" data-testid="status-bar">
      {disconnected ? (
        <span className="uc-status-disconnected">{t(lang, "status.disconnected")}</span>
      ) : null}
      <div className="uc-status-primary">
        <Chip
          label={t(lang, "status.mode")}
          value={health(
            (() => {
              const m = body?.mode;
              if (!m) return "—";
              const key = `status.mode.${String(m).toUpperCase()}`;
              const lab = t(lang, key);
              return lab !== key ? lab : String(m);
            })(),
          )}
        />
        <Chip
          label={t(lang, "status.dq")}
          value={whenLoaded(lang, dq.isLoading, String(sessionDq))}
          title={t(lang, "status.dq.full")}
          testId="status-dq"
        />
        <Chip
          label={t(lang, "status.asOf")}
          value={health(asOfVal)}
          title={`${t(lang, "status.asOf.full")}: ${formatMarketTs(dataTime)}`}
        />
        <Chip
          label={t(lang, "status.frames")}
          value={whenLoaded(lang, dq.isLoading, neoVal)}
          title={neoTitle}
          testId="status-neo-frames"
        />
        <Chip label={t(lang, "status.ssi")} value={health(ssiVal)} title={ssiTitle} />
        <Chip
          label={t(lang, "status.latency")}
          value={health(rtt)}
          title={t(lang, "status.latency.full")}
          testId="status-latency"
        />
        <Chip
          label={t(lang, "status.hash")}
          value={health(hash8)}
          title={data?.engine_config_hash || undefined}
        />
      </div>
      <div className="uc-status-secondary" aria-hidden={false}>
        <Chip label={t(lang, "status.lastRefresh")} value={health(refreshed)} />
        <span className="uc-status-clock">{clock}</span>
      </div>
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
