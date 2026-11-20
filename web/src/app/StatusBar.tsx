import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiGet } from "../api/client";
import type { HealthData } from "../api/types";
import { formatMarketTs } from "../format/time";
import { isLiveStale } from "../format/stale";
import { t } from "../i18n";
import type { Lang } from "../state/prefs";

export function StatusBar({ lang, refreshKey }: { lang: Lang; refreshKey: number }) {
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

  const body = q.data?.body;
  const data = body?.data;
  const disconnected = q.isError;
  const stale = isLiveStale(body?.mode, body?.data_as_of ?? undefined);
  const hash8 = (data?.engine_config_hash || body?.engine_config_hash || "").slice(0, 8) || "—";
  const neo = data?.neo;
  const ssi = data?.ssi;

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
    >
      {disconnected ? (
        <span style={{ color: "var(--down)" }}>{t(lang, "status.disconnected")}</span>
      ) : null}
      <span>
        {t(lang, "status.mode")} {body?.mode || "—"}
      </span>
      <span title={JSON.stringify(neo || {})}>
        {t(lang, "status.neo")} {neo?.last_frame_ts ? formatMarketTs(neo.last_frame_ts) : "—"}
        {neo?.frames_today != null ? ` · ${neo.frames_today}` : ""}
      </span>
      <span title={JSON.stringify(ssi || {})}>
        {t(lang, "status.ssi")} {ssi?.last_daily_bar_date || "—"}
        {ssi?.missing_vs_calendar != null ? ` · miss ${ssi.missing_vs_calendar}` : ""}
      </span>
      <span>
        {t(lang, "status.asOf")} {formatMarketTs(body?.data_as_of)}
        {stale ? " STALE" : ""}
      </span>
      <span>
        {t(lang, "status.dq")} {data?.dq_status || "—"}
      </span>
      <span>
        {t(lang, "status.latency")} {q.data ? `${Math.round(q.data.rttMs)}ms` : "—"}
      </span>
      <span>
        {t(lang, "status.hash")} {hash8}
      </span>
      <span>
        {t(lang, "status.lastRefresh")}{" "}
        {q.dataUpdatedAt ? formatMarketTs(new Date(q.dataUpdatedAt).toISOString()) : "—"}
      </span>
      <span style={{ marginLeft: "auto" }}>{clock}</span>
    </footer>
  );
}
