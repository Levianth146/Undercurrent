import { useQuery } from "@tanstack/react-query";
import { apiGet } from "../../api/client";
import { t } from "../../i18n";
import type { Lang } from "../../state/prefs";
import { formatPrice } from "../../format/price";
import { formatQty } from "../../format/qty";
import { formatVnd } from "../../format/vnd";
type Level = { level?: number; px?: string; qty?: number };
type Ctx = {
  book?: { bid?: Level[]; ask?: Level[] };
  adv20_vnd?: string | null;
  sigma_d?: number | null;
  position?: { qty?: number; qty_settled?: number; unsettled_qty?: number } | null;
};

export function PretradeIdleContext({
  lang,
  symbol,
  asOf,
  portfolio,
}: {
  lang: Lang;
  symbol: string;
  asOf: string;
  portfolio: string;
}) {
  const q = useQuery({
    queryKey: ["pretrade-context", symbol, asOf, portfolio],
    queryFn: () =>
      apiGet<Ctx>(
        `/pretrade/context?symbol=${encodeURIComponent(symbol)}&as_of=${encodeURIComponent(asOf)}&portfolio=${encodeURIComponent(portfolio)}`,
      ),
    enabled: !!symbol && !!asOf,
  });
  const d = q.data?.body.data;
  const bids = d?.book?.bid || [];
  const asks = d?.book?.ask || [];
  const pos = d?.position;

  return (
    <div
      data-testid="pretrade-idle"
      style={{ padding: 8, borderBottom: "1px solid var(--grid)", fontFamily: "var(--font-ui)" }}
    >
      <strong>{t(lang, "pretrade.idleTitle")}</strong>
      <div style={{ display: "flex", gap: 16, marginTop: 6, flexWrap: "wrap" }}>
        <table style={{ borderCollapse: "collapse", fontSize: 12 }}>
          <thead>
            <tr>
              <th style={{ textAlign: "left", paddingRight: 8 }}>{t(lang, "col.level")}</th>
              <th style={{ textAlign: "right", paddingRight: 8 }}>Bid</th>
              <th style={{ textAlign: "right", paddingRight: 8 }}>{t(lang, "col.qty")}</th>
              <th style={{ textAlign: "right", paddingRight: 8 }}>Ask</th>
              <th style={{ textAlign: "right" }}>{t(lang, "col.qty")}</th>
            </tr>
          </thead>
          <tbody>
            {[0, 1, 2].map((i) => (
              <tr key={i}>
                <td style={{ fontFamily: "var(--font-mono)" }}>{i + 1}</td>
                <td style={{ fontFamily: "var(--font-mono)", textAlign: "right", paddingRight: 8 }}>
                  {formatPrice(bids[i]?.px, lang)}
                </td>
                <td style={{ fontFamily: "var(--font-mono)", textAlign: "right", paddingRight: 8 }}>
                  {formatQty(bids[i]?.qty, lang)}
                </td>
                <td style={{ fontFamily: "var(--font-mono)", textAlign: "right", paddingRight: 8 }}>
                  {formatPrice(asks[i]?.px, lang)}
                </td>
                <td style={{ fontFamily: "var(--font-mono)", textAlign: "right" }}>
                  {formatQty(asks[i]?.qty, lang)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <div style={{ fontFamily: "var(--font-mono)", fontSize: 12, lineHeight: 1.5 }}>
          <div>
            ADV20: {formatVnd(d?.adv20_vnd, lang)}
          </div>
          <div>
            σ_d:{" "}
            {d?.sigma_d != null ? Number(d.sigma_d).toFixed(4) : "—"}
          </div>
          <div>
            {t(lang, "pretrade.position")}: {formatQty(pos?.qty, lang)} (
            {t(lang, "portfolio.settled")} {formatQty(pos?.qty_settled, lang)} ·{" "}
            {t(lang, "portfolio.unsettled")} {formatQty(pos?.unsettled_qty, lang)})
          </div>
        </div>
      </div>
    </div>
  );
}
