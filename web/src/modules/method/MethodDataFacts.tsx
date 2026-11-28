import { useQuery } from "@tanstack/react-query";
import { apiGet } from "../../api/client";
import { PanelState } from "../../components/PanelState";
import { t } from "../../i18n";
import type { Lang } from "../../state/prefs";

type Landing = {
  sessions?: { collected?: number; first?: string | null; last?: string | null };
  symbols?: { equities?: number; indices?: number };
};
type Trend = { points?: { frames?: number | null }[] };

const day = (iso: string) => `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}`;

/** What data exists right now. The method text states no counts or dates of its own. */
export function MethodDataFacts({ lang }: { lang: Lang }) {
  const landing = useQuery({
    queryKey: ["landing-facts"],
    queryFn: () => apiGet<Landing>("/landing"),
  });
  const trend = useQuery({
    queryKey: ["dq-trend", "method"],
    queryFn: () => apiGet<Trend>("/dq/trend"),
  });
  if (landing.isLoading || trend.isLoading) return <PanelState lang={lang} kind="loading" />;

  const sessions = landing.data?.body.data?.sessions;
  const symbols = landing.data?.body.data?.symbols;
  const frames = (trend.data?.body.data?.points ?? [])
    .map((p) => p.frames)
    .filter((n): n is number => !!n);
  const num = (n: number) => n.toLocaleString(lang === "en" ? "en-US" : "vi-VN");
  const lines: string[] = [];
  if (sessions?.collected && sessions.first && sessions.last) {
    lines.push(
      t(lang, "method.facts.sessions")
        .replace("{n}", num(sessions.collected))
        .replace("{a}", day(sessions.first))
        .replace("{b}", day(sessions.last)),
    );
  }
  if (frames.length) {
    lines.push(
      t(lang, "method.facts.frames")
        .replace("{a}", num(Math.min(...frames)))
        .replace("{b}", num(Math.max(...frames)))
        .replace("{n}", num(frames.length)),
    );
  }
  if (symbols?.equities) {
    lines.push(
      t(lang, "method.facts.symbols")
        .replace("{e}", num(symbols.equities))
        .replace("{i}", num(symbols.indices ?? 0)),
    );
  }

  return (
    <section data-testid="method-data-facts">
      <p>{t(lang, "method.facts.title")}</p>
      {lines.length ? (
        <ul>
          {lines.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
      ) : (
        <p>{t(lang, "state.noData")}</p>
      )}
    </section>
  );
}
