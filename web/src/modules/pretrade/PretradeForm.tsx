import { t } from "../../i18n";
import type { Lang } from "../../state/prefs";

export type PretradeTicket = {
  symbol: string;
  side: "BUY" | "SELL";
  notional: string;
  qty: string;
  useQty: boolean;
  limit: string;
  rho: string;
  portfolio: string;
  asOf: string;
};

export function PretradeForm({
  lang,
  ticket,
  onChange,
  onRun,
  busy,
}: {
  lang: Lang;
  ticket: PretradeTicket;
  onChange: (next: PretradeTicket) => void;
  /** Optional ticket snapshot — form submit passes DOM values so Playwright fill is honored. */
  onRun: (ticket?: PretradeTicket) => void;
  busy?: boolean;
}) {
  const set = <K extends keyof PretradeTicket>(k: K, v: PretradeTicket[K]) =>
    onChange({ ...ticket, [k]: v });

  return (
    <form
      style={{
        display: "grid",
        gridTemplateColumns: "120px 1fr",
        gap: 4,
        padding: 8,
        maxWidth: 420,
        alignItems: "center",
      }}
      onSubmit={(e) => {
        e.preventDefault();
        const form = e.currentTarget;
        const val = (id: string) =>
          (form.querySelector(`#${id}`) as HTMLInputElement | HTMLSelectElement | null)?.value ?? "";
        const next: PretradeTicket = {
          ...ticket,
          symbol: val("pt-symbol").toUpperCase() || ticket.symbol,
          side: (val("pt-side") as "BUY" | "SELL") || ticket.side,
          notional: val("pt-notional") || ticket.notional,
          qty: val("pt-qty") || ticket.qty,
          limit: val("pt-limit"),
          rho: val("pt-rho") || ticket.rho,
          portfolio: val("pt-portfolio") || ticket.portfolio,
          asOf: val("pt-asof") || ticket.asOf,
        };
        onChange(next);
        onRun(next);
      }}
      data-testid="pretrade-form"
    >
      <label htmlFor="pt-symbol">{t(lang, "pretrade.symbol")}</label>
      <input
        id="pt-symbol"
        value={ticket.symbol}
        onChange={(e) => set("symbol", e.target.value.toUpperCase())}
        data-testid="pretrade-symbol"
      />
      <label htmlFor="pt-side">{t(lang, "pretrade.side")}</label>
      <select
        id="pt-side"
        value={ticket.side}
        onChange={(e) => set("side", e.target.value as "BUY" | "SELL")}
        data-testid="pretrade-side"
      >
        <option value="BUY">{t(lang, "pretrade.side.buy")}</option>
        <option value="SELL">{t(lang, "pretrade.side.sell")}</option>
      </select>
      <label htmlFor="pt-notional">{t(lang, "pretrade.notional")}</label>
      <input
        id="pt-notional"
        value={ticket.notional}
        disabled={ticket.useQty}
        onChange={(e) => set("notional", e.target.value)}
        data-testid="pretrade-notional"
      />
      <label htmlFor="pt-qty">{t(lang, "pretrade.qty")}</label>
      <div style={{ display: "flex", gap: 4 }}>
        <input
          id="pt-qty"
          value={ticket.qty}
          disabled={!ticket.useQty}
          onChange={(e) => set("qty", e.target.value)}
        />
        <label style={{ display: "flex", alignItems: "center", gap: 4, whiteSpace: "nowrap" }}>
          <input
            type="checkbox"
            checked={ticket.useQty}
            onChange={(e) => set("useQty", e.target.checked)}
          />
          qty
        </label>
      </div>
      <label htmlFor="pt-limit">{t(lang, "pretrade.limit")}</label>
      <input id="pt-limit" value={ticket.limit} onChange={(e) => set("limit", e.target.value)} />
      <label htmlFor="pt-rho">{t(lang, "pretrade.rho")}</label>
      <input id="pt-rho" value={ticket.rho} onChange={(e) => set("rho", e.target.value)} />
      <label htmlFor="pt-portfolio">{t(lang, "pretrade.portfolio")}</label>
      <input
        id="pt-portfolio"
        value={ticket.portfolio}
        onChange={(e) => set("portfolio", e.target.value)}
      />
      <label htmlFor="pt-asof">{t(lang, "pretrade.asOf")}</label>
      <input
        id="pt-asof"
        value={ticket.asOf}
        onChange={(e) => set("asOf", e.target.value)}
        data-testid="pretrade-asof"
        style={{ fontFamily: "var(--font-mono)" }}
      />
      <span />
      <button type="submit" className="primary" disabled={busy} data-testid="pretrade-run">
        {t(lang, "pretrade.run")}
      </button>
    </form>
  );
}
