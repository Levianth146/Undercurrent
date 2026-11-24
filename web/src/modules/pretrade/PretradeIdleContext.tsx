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

  const b1 = bids[0];
  const a1 = asks[0];
  return (
    <div
      data-testid="pretrade-idle"
      className="uc-pretrade-idle-strip"
      style={{
        padding: "4px 8px",
        borderBottom: "1px solid var(--grid)",
        fontFamily: "var(--font-ui)",
        fontSize: 12,
        display: "flex",
        gap: 14,
        alignItems: "center",
        flexWrap: "wrap",
        flex: "0 0 auto",
      }}
    >
      <strong style={{ fontSize: 12 }}>{t(lang, "pretrade.idleTitle")}</strong>
      <span style={{ fontFamily: "var(--font-mono)" }}>
        L1 {formatPrice(b1?.px, lang)}×{formatQty(b1?.qty, lang)} /{" "}
        {formatPrice(a1?.px, lang)}×{formatQty(a1?.qty, lang)}
      </span>
      <span style={{ fontFamily: "var(--font-mono)" }}>ADV20 {formatVnd(d?.adv20_vnd, lang)}</span>
      <span style={{ fontFamily: "var(--font-mono)" }}>
        σ_d {d?.sigma_d != null ? Number(d.sigma_d).toFixed(4) : "—"}
      </span>
      <span style={{ fontFamily: "var(--font-mono)" }}>
        {t(lang, "pretrade.position")} {formatQty(pos?.qty, lang)}
      </span>
    </div>
  );
}
