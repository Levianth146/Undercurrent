import { useQuery } from "@tanstack/react-query";
import { apiGet } from "../../api/client";
import { t } from "../../i18n";
import type { Lang } from "../../state/prefs";
import { PanelState } from "../../components/PanelState";

type Level = { px?: string | number; qty?: number; price?: string | number };

function BookSide({
  title,
  levels,
  highlight,
}: {
  title: string;
  levels: Level[];
  highlight?: number;
}) {
  return (
    <div style={{ flex: 1 }}>
      <div style={{ fontWeight: 600 }}>{title}</div>
      <table style={{ width: "100%", borderCollapse: "collapse", fontFamily: "var(--font-mono)" }}>
        <tbody>
          {(levels.length ? levels : [{}, {}, {}]).slice(0, 3).map((lv, i) => (
            <tr
              key={i}
              style={{ background: highlight === i + 1 || highlight === i ? "rgba(76,141,203,0.25)" : undefined }}
            >
              <td style={{ borderBottom: "1px solid var(--grid)", padding: 2 }}>
                {lv.px ?? lv.price ?? "—"}
              </td>
              <td style={{ borderBottom: "1px solid var(--grid)", padding: 2, textAlign: "right" }}>
                {lv.qty ?? "—"}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function BookEventInspector({ lang, eventId }: { lang: Lang; eventId: number }) {
  const q = useQuery({
    queryKey: ["book-event", eventId],
    queryFn: () =>
      apiGet<{
        book_before?: { bid?: Level[]; ask?: Level[] };
        book_after?: { bid?: Level[]; ask?: Level[] };
        details?: { pulled_level?: number };
        kind?: string;
        symbol?: string;
      }>(`/book/events/${eventId}`),
  });
  if (q.isLoading) return <PanelState lang={lang} kind="loading" />;
  if (q.isError) return <PanelState lang={lang} kind="error" />;
  const d = q.data?.body.data;
  const pulled = d?.details?.pulled_level;
  const before = d?.book_before || {};
  const after = d?.book_after || {};
  return (
    <div style={{ padding: 8, borderTop: "1px solid var(--grid)" }} data-testid="book-inspector">
      <strong>
        {t(lang, "book.inspector")} · {d?.symbol} · {d?.kind}
      </strong>
      <div style={{ display: "flex", gap: 12, marginTop: 4 }}>
        <div style={{ flex: 1 }}>
          <div style={{ color: "var(--muted)", marginBottom: 2 }}>{t(lang, "book.before")}</div>
          <div style={{ display: "flex", gap: 8 }}>
            <BookSide title={t(lang, "book.bid")} levels={before.bid || []} highlight={pulled} />
            <BookSide title={t(lang, "book.ask")} levels={before.ask || []} highlight={pulled} />
          </div>
        </div>
        <div style={{ flex: 1 }}>
          <div style={{ color: "var(--muted)", marginBottom: 2 }}>{t(lang, "book.after")}</div>
          <div style={{ display: "flex", gap: 8 }}>
            <BookSide title={t(lang, "book.bid")} levels={after.bid || []} highlight={pulled} />
            <BookSide title={t(lang, "book.ask")} levels={after.ask || []} highlight={pulled} />
          </div>
        </div>
      </div>
    </div>
  );
}
