import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiGet } from "../api/client";
import type { HealthData } from "../api/types";
import { formatMarketTs } from "../format/time";
import { isLiveStale } from "../format/stale";
import { t } from "../i18n";
import type { Lang } from "../state/prefs";

type DqData = { quality?: string };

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
  useEffect(() => {
    const id = setInterval(() => setClock(formatMarketTs(new Date().toISOString())), 1000);
    return () => clearInterval(id);
  }, []);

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
  // Selected session quality: DQ envelope quality for that date (OK for 16..19)
  const sessionDq =
    dq.data?.body.quality ||
    dq.data?.body.data?.quality ||
    data?.dq_status ||
    "—";
  const dataTime = body?.data_as_of || neo?.last_frame_ts || null;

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
        fontFamily: "var(--font-mono)",
        fontSize: 11,
      }}
      data-testid="status-bar"
    >
      {disconnected ? (
        <span style={{ color: "var(--down)" }}>{t(lang, "status.disconnected")}</span>
      ) : null}
      <span>
        {t(lang, "status.mode")}: {body?.mode || "—"}
      </span>
      <span>
        {t(lang, "status.neo")}: {neo?.last_frame_ts ? formatMarketTs(neo.last_frame_ts) : "—"}
        {neo?.frames_today != null ? ` · ${t(lang, "status.frames")} ${neo.frames_today}` : ""}
      </span>
      <span>
        {t(lang, "status.ssi")}: {ssi?.last_daily_bar_date || "—"}
        {ssi?.missing_vs_calendar != null
          ? ` · ${t(lang, "status.missing")} ${ssi.missing_vs_calendar}`
          : ""}
      </span>
      <span>
        {t(lang, "status.asOf")}: {formatMarketTs(dataTime)}
        {stale ? " STALE" : ""}
      </span>
      <span data-testid="status-dq">
        {t(lang, "status.dq")}: {sessionDq}
      </span>
      <span title={t(lang, "status.latency")} data-testid="status-latency">
        {t(lang, "status.latency")}: {q.data ? `${Math.round(q.data.rttMs)} ms` : "—"}
      </span>
      <span>
        {t(lang, "status.hash")}: {hash8}
      </span>
      <span>
        {t(lang, "status.lastRefresh")}:{" "}
        {q.dataUpdatedAt ? formatMarketTs(new Date(q.dataUpdatedAt).toISOString()) : "—"}
      </span>
      <span style={{ marginLeft: "auto" }}>{clock}</span>
    </footer>
  );
}
