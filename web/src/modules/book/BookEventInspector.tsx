import { useQuery } from "@tanstack/react-query";
import { apiGet } from "../../api/client";
import { t } from "../../i18n";
import type { Lang } from "../../state/prefs";
import { PanelState } from "../../components/PanelState";
import { formatQty } from "../../format/qty";
import { formatPrice } from "../../format/price";

type Level = { px?: string | number; qty?: number; price?: string | number };

function BookSide({
  title,
  levels,
  highlight,
  lang,
}: {
  title: string;
  levels: Level[];
  highlight?: number;
  lang: Lang;
}) {
  return (
    <div style={{ flex: 1 }}>
      <div style={{ fontWeight: 600 }}>{title}</div>
      <table style={{ width: "100%", borderCollapse: "collapse", fontFamily: "var(--font-mono)" }}>
        <tbody>
          {(levels.length ? levels : [{}, {}, {}]).slice(0, 3).map((lv, i) => (
            <tr
              key={i}
              style={{
                background:
                  highlight === i + 1 || highlight === i ? "rgba(76,141,203,0.25)" : undefined,
              }}
            >
              <td style={{ borderBottom: "1px solid var(--grid)", padding: 2 }}>
                {formatPrice(lv.px ?? lv.price, lang)}
              </td>
              <td style={{ borderBottom: "1px solid var(--grid)", padding: 2, textAlign: "right" }}>
                {formatQty(lv.qty, lang)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function parseDetails(raw: unknown): Record<string, unknown> {
  if (!raw) return {};
  if (typeof raw === "string") {
    try {
      const v = JSON.parse(raw) as unknown;
      return typeof v === "object" && v && !Array.isArray(v) ? (v as Record<string, unknown>) : {};
    } catch {
      return {};
    }
  }
  if (typeof raw === "object" && !Array.isArray(raw)) return raw as Record<string, unknown>;
  return {};
}

export function BookEventInspector({ lang, eventId }: { lang: Lang; eventId: number }) {
  const q = useQuery({
    queryKey: ["book-event", eventId],
    queryFn: () =>
      apiGet<{
        book_before?: { bid?: Level[]; ask?: Level[] };
        book_after?: { bid?: Level[]; ask?: Level[] };
        details?: Record<string, unknown> | string;
        kind?: string;
        symbol?: string;
        qty?: number;
        side?: string;
        price?: string | number;
      }>(`/book/events/${eventId}`),
  });
  if (q.isLoading) return <PanelState lang={lang} kind="loading" />;
  if (q.isError) return <PanelState lang={lang} kind="error" />;
  const d = q.data?.body.data;
  const details = parseDetails(d?.details);
  const pulled = details.pulled_level as number | undefined;
  const before = d?.book_before || {};
  const after = d?.book_after || {};
  const wallQty = (details.wall_qty_t0 as number | undefined) ?? d?.qty;
  const netCancel = details.net_cancel as number | undefined;
  return (
    <div style={{ padding: 8, borderTop: "1px solid var(--grid)" }} data-testid="book-inspector">
      <strong>
        {t(lang, "book.inspector")} · {d?.symbol} · {d?.kind} · {d?.side}
      </strong>
      <div
        style={{
          display: "flex",
          gap: 16,
          marginTop: 4,
          fontFamily: "var(--font-mono)",
          fontSize: 12,
        }}
      >
        <span>
          {t(lang, "col.wallQtyT0")}: {formatQty(wallQty, lang)}
        </span>
        <span>
          {t(lang, "col.netCancel")}: {formatQty(netCancel, lang)}
        </span>
        <span>
          {t(lang, "col.price")}: {formatPrice(d?.price, lang)}
        </span>
      </div>
      <div style={{ display: "flex", gap: 12, marginTop: 4 }}>
        <div style={{ flex: 1 }}>
          <div style={{ color: "var(--muted)", marginBottom: 2 }}>{t(lang, "book.before")}</div>
          <div style={{ display: "flex", gap: 8 }}>
            <BookSide
              title={t(lang, "book.bid")}
              levels={before.bid || []}
              highlight={pulled}
              lang={lang}
            />
            <BookSide
              title={t(lang, "book.ask")}
              levels={before.ask || []}
              highlight={pulled}
              lang={lang}
            />
          </div>
        </div>
        <div style={{ flex: 1 }}>
          <div style={{ color: "var(--muted)", marginBottom: 2 }}>{t(lang, "book.after")}</div>
          <div style={{ display: "flex", gap: 8 }}>
            <BookSide
              title={t(lang, "book.bid")}
              levels={after.bid || []}
              highlight={pulled}
              lang={lang}
            />
            <BookSide
              title={t(lang, "book.ask")}
              levels={after.ask || []}
              highlight={pulled}
              lang={lang}
            />
          </div>
        </div>
      </div>
    </div>
  );
}
