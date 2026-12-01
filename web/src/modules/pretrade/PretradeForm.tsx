import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiGet } from "../../api/client";
import { SymbolCombobox } from "../../components/SymbolCombobox";
import { formatPrice } from "../../format/price";
import { isLimitInvalid, type LimitCheck } from "./limitCheck";
import { useLimitCheck, usePretradeContext } from "./usePretradeContext";
import {
  deriveNotional,
  deriveQty,
  formatDecimalInput,
  groupDigits,
  isLotMultiple,
  parseDecimalInput,
  parseIntInput,
} from "../../format/numberInput";
import { formatQty } from "../../format/qty";
import { formatVnd } from "../../format/vnd";
import { t } from "../../i18n";
import type { Lang } from "../../state/prefs";
import { whenLoaded } from "../../format/pending";

export type PretradeTicket = {
  symbol: string;
  side: "BUY" | "SELL";
  /** Raw digits (VND). */
  notional: string;
  /** Raw digits (shares). */
  qty: string;
  useQty: boolean;
  /** Raw digits (VND) or "". */
  limit: string;
  /** Dot-decimal string sent to the API ("0.10"). */
  rho: string;
  portfolio: string;
  /** Session date + slot from the context bar; never typed by hand. */
  asOf: string;
};

const RHO_STEP = 0.05;
const RHO_MIN = 0.05;
const RHO_MAX = 1;

/** "2026-11-19T10:30:00+07:00" → "19/11/2026 10:30" */
export function evalTimeLabel(asOf: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}:\d{2})/.exec(asOf);
  return m ? `${m[3]}/${m[2]}/${m[1]} ${m[4]}` : asOf;
}

function clampRho(v: number): number {
  return Math.min(RHO_MAX, Math.max(RHO_MIN, Math.round(v * 100) / 100));
}

function LimitMessages({
  lang,
  side,
  check,
}: {
  lang: Lang;
  side: "BUY" | "SELL";
  check: LimitCheck;
}) {
  const px = (v: number | null) => (v == null ? "—" : formatPrice(v, lang));
  const errors: string[] = [];
  if (check.badTick != null) {
    errors.push(t(lang, "pretrade.err.limitTick").replace("{tick}", px(check.badTick)));
  }
  if (check.outsideBand) {
    errors.push(
      t(lang, "pretrade.err.limitBand")
        .replace("{floor}", px(check.outsideBand.floor))
        .replace("{ceil}", px(check.outsideBand.ceil)),
    );
  }
  const warn = check.blocksBook
    ? t(lang, `pretrade.warn.limitBlocks.${side}`).replace("{best}", px(check.blocksBook.best))
    : null;
  return (
    <div id="pt-limit-msg" className="uc-pt-limit-msg" aria-live="polite">
      {errors.map((m) => (
        <span key={m} className="uc-pt-err" data-testid="pretrade-limit-error">
          {m}
        </span>
      ))}
      {warn ? (
        <span className="uc-pt-warn" data-testid="pretrade-limit-warning">
          {warn}
        </span>
      ) : null}
    </div>
  );
}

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
  onRun: (ticket?: PretradeTicket) => void;
  busy?: boolean;
}) {
  const set = <K extends keyof PretradeTicket>(k: K, v: PretradeTicket[K]) =>
    onChange({ ...ticket, [k]: v });
  const [symbolOk, setSymbolOk] = useState(true);
  const [rhoText, setRhoText] = useState<string | null>(null);

  const ctx = usePretradeContext(ticket.symbol, ticket.asOf, ticket.portfolio, symbolOk);
  const portfolios = useQuery({
    queryKey: ["portfolios"],
    queryFn: () => apiGet<{ code: string }[]>("/portfolios"),
    staleTime: Infinity,
  });

  const book = ctx.data?.body.data?.book;
  // Stated under the field. It does not stop the computation, only the simulated order.
  const limit = useLimitCheck(ticket);
  const ref = ticket.side === "BUY" ? book?.ask?.[0]?.px : book?.bid?.[0]?.px;
  const pRef = ref != null ? Number(ref) : null;
  const notionalN = parseIntInput(ticket.notional);
  const qtyN = parseIntInput(ticket.qty);
  const derivedQty = deriveQty(notionalN, pRef);
  const derivedNotional = deriveNotional(qtyN, pRef);
  const rho = Number(ticket.rho);

  const qtyErr = ticket.useQty && !isLotMultiple(qtyN) ? t(lang, "pretrade.err.lot") : null;
  const notionalErr = !ticket.useQty && !(notionalN && notionalN > 0) ? t(lang, "pretrade.err.notional") : null;
  const symbolErr = symbolOk ? null : t(lang, "pretrade.err.symbol");
  const rhoErr = rhoText != null && parseDecimalInput(rhoText, lang) == null ? t(lang, "pretrade.err.rho") : null;
  const err = symbolErr || qtyErr || notionalErr || rhoErr;

  const portfolioRows = portfolios.data?.body.data || [];
  const portfolioOpts = portfolioRows.some((p) => p.code === ticket.portfolio)
    ? portfolioRows
    : [{ code: ticket.portfolio }, ...portfolioRows];

  const stepRho = (dir: 1 | -1) => {
    setRhoText(null);
    set("rho", clampRho((Number.isFinite(rho) ? rho : 0.1) + dir * RHO_STEP).toFixed(2));
  };

  return (
    <form
      className="uc-pt-form"
      onSubmit={(e) => {
        e.preventDefault();
        if (err) return;
        onRun(ticket);
      }}
      data-testid="pretrade-form"
      noValidate
    >
      <label htmlFor="pt-symbol">{t(lang, "pretrade.symbol")}</label>
      <SymbolCombobox
        lang={lang}
        id="pt-symbol"
        testId="pretrade-symbol"
        value={ticket.symbol}
        onChange={(s) => set("symbol", s)}
        onValidity={setSymbolOk}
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

      <span id="pt-mode-label" className="uc-pt-label">{t(lang, "pretrade.inputBy")}</span>
      <div className="uc-segmented" role="radiogroup" aria-labelledby="pt-mode-label">
        <button
          type="button"
          role="radio"
          aria-checked={!ticket.useQty}
          data-active={!ticket.useQty || undefined}
          onClick={() => set("useQty", false)}
          data-testid="pretrade-mode-notional"
        >
          {t(lang, "pretrade.mode.notional")}
        </button>
        <button
          type="button"
          role="radio"
          aria-checked={ticket.useQty}
          data-active={ticket.useQty || undefined}
          onClick={() =>
            onChange({
              ...ticket,
              useQty: true,
              qty: ticket.qty || (derivedQty ? String(derivedQty) : ""),
            })
          }
          data-testid="pretrade-mode-qty"
        >
          {t(lang, "pretrade.mode.qty")}
        </button>
      </div>

      <label htmlFor="pt-notional">{t(lang, "pretrade.notional")}</label>
      {ticket.useQty ? (
        <output id="pt-notional" className="uc-pt-derived" data-testid="pretrade-notional-derived">
          ≈ {whenLoaded(lang, ctx.isLoading, derivedNotional != null ? formatVnd(derivedNotional, lang) : "—")}
        </output>
      ) : (
        <span className="uc-pt-unit-field">
          <input
            id="pt-notional"
            inputMode="numeric"
            value={groupDigits(ticket.notional, lang)}
            onChange={(e) => set("notional", e.target.value.replace(/\D/g, ""))}
            aria-invalid={!!notionalErr || undefined}
            data-testid="pretrade-notional"
          />
          <span className="uc-pt-unit">VND</span>
        </span>
      )}

      <label htmlFor="pt-qty">{t(lang, "pretrade.qty")}</label>
      {ticket.useQty ? (
        <span className="uc-pt-unit-field">
          <input
            id="pt-qty"
            inputMode="numeric"
            value={groupDigits(ticket.qty, lang)}
            onChange={(e) => set("qty", e.target.value.replace(/\D/g, ""))}
            aria-invalid={!!qtyErr || undefined}
            aria-describedby={qtyErr ? "pt-err" : undefined}
            data-testid="pretrade-qty"
          />
          <span className="uc-pt-unit">{t(lang, "unit.shares")}</span>
        </span>
      ) : (
        <output id="pt-qty" className="uc-pt-derived" data-testid="pretrade-qty-derived">
          ≈{" "}
          {whenLoaded(
            lang,
            ctx.isLoading,
            derivedQty != null ? `${formatQty(derivedQty, lang)} ${t(lang, "unit.shares")}` : "—",
          )}
        </output>
      )}

      <label htmlFor="pt-limit">{t(lang, "pretrade.limit")}</label>
      <span className="uc-pt-unit-field">
        <input
          id="pt-limit"
          inputMode="numeric"
          value={groupDigits(ticket.limit, lang)}
          placeholder={t(lang, "pretrade.limit.none")}
          onChange={(e) => set("limit", e.target.value.replace(/\D/g, ""))}
          aria-invalid={isLimitInvalid(limit) || undefined}
          aria-describedby="pt-limit-msg"
          data-testid="pretrade-limit"
        />
        <span className="uc-pt-unit">VND</span>
      </span>
      <LimitMessages lang={lang} side={ticket.side} check={limit} />

      <label htmlFor="pt-rho">{t(lang, "pretrade.rho")}</label>
      <span className="uc-stepper">
        <button
          type="button"
          onClick={() => stepRho(-1)}
          disabled={rho <= RHO_MIN}
          aria-label={t(lang, "pretrade.rho.dec")}
          data-testid="pretrade-rho-dec"
        >
          −
        </button>
        <input
          id="pt-rho"
          inputMode="decimal"
          value={rhoText ?? (Number.isFinite(rho) ? formatDecimalInput(rho, lang) : ticket.rho)}
          onChange={(e) => {
            setRhoText(e.target.value);
            const v = parseDecimalInput(e.target.value, lang);
            if (v != null) set("rho", clampRho(v).toFixed(2));
          }}
          onBlur={() => setRhoText(null)}
          onKeyDown={(e) => {
            if (e.key === "ArrowUp") {
              e.preventDefault();
              stepRho(1);
            } else if (e.key === "ArrowDown") {
              e.preventDefault();
              stepRho(-1);
            }
          }}
          aria-invalid={!!rhoErr || undefined}
          data-testid="pretrade-rho"
        />
        <button
          type="button"
          onClick={() => stepRho(1)}
          disabled={rho >= RHO_MAX}
          aria-label={t(lang, "pretrade.rho.inc")}
          data-testid="pretrade-rho-inc"
        >
          +
        </button>
      </span>

      <label htmlFor="pt-portfolio">{t(lang, "pretrade.portfolio")}</label>
      <select
        id="pt-portfolio"
        value={ticket.portfolio}
        onChange={(e) => set("portfolio", e.target.value)}
        data-testid="pretrade-portfolio"
      >
        {portfolioOpts.map((p) => (
          <option key={p.code} value={p.code}>
            {p.code}
          </option>
        ))}
      </select>

      <span className="uc-pt-label">{t(lang, "pretrade.asOf")}</span>
      <output
        className="uc-pt-derived"
        title={t(lang, "pretrade.asOf.hint")}
        data-testid="pretrade-eval-time"
      >
        {evalTimeLabel(ticket.asOf)}
      </output>

      <span />
      <div className="uc-pt-submit">
        <button
          type="submit"
          className="primary"
          disabled={busy || !!err}
          data-testid="pretrade-run"
          title={t(lang, "pretrade.run")}
          aria-label={t(lang, "pretrade.run")}
        >
          {t(lang, "pretrade.runShort")}
        </button>
        {err ? (
          <span id="pt-err" className="uc-pt-err" role="alert" data-testid="pretrade-form-error">
            {err}
          </span>
        ) : null}
      </div>
    </form>
  );
}
