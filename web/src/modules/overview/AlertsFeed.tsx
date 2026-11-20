import { useQuery } from "@tanstack/react-query";
import { apiGet } from "../../api/client";
import { t } from "../../i18n";
import type { Lang } from "../../state/prefs";
import { formatMarketTs } from "../../format/time";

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
  const q = useQuery({
    queryKey: ["foreign-alerts", date, slot, refreshKey],
    queryFn: () =>
      apiGet<{ alerts?: { symbol?: string; class?: string; ts?: string; severity?: string }[] }>(
        `/foreign/${date}?at=${encodeURIComponent(slot)}`,
      ),
  });
  const alerts = q.data?.body.data?.alerts || [];
  return (
    <div style={{ padding: 8, borderTop: "1px solid var(--grid)", flex: 1 }}>
      <strong>{t(lang, "overview.alerts")}</strong>
      {alerts.length === 0 ? (
        <div style={{ color: "var(--muted)" }}>{t(lang, "overview.alertsEmpty")}</div>
      ) : (
        <ul style={{ margin: "4px 0", paddingLeft: 16 }}>
          {alerts.slice(0, 20).map((a, i) => (
            <li key={i} style={{ fontFamily: "var(--font-mono)" }}>
              {a.symbol} {a.class || a.severity} {formatMarketTs(a.ts)}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
