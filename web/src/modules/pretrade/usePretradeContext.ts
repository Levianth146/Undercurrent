import { useQuery } from "@tanstack/react-query";
import { apiGet } from "../../api/client";
import { useSymbols } from "../../components/SymbolCombobox";
import { checkLimit, type LimitCheck } from "./limitCheck";
import { tickBands } from "./tickRules";

export type PretradeCtx = {
  book?: { bid?: { px?: string }[]; ask?: { px?: string }[] };
  ceil_px?: string | null;
  floor_px?: string | null;
};

/** Book and price band at `asOf`; one cache entry shared by the form and the results. */
export function usePretradeContext(
  symbol: string,
  asOf: string,
  portfolio: string,
  enabled = true,
) {
  return useQuery({
    queryKey: ["pretrade-context", symbol, asOf, portfolio],
    queryFn: () =>
      apiGet<PretradeCtx>(
        `/pretrade/context?symbol=${encodeURIComponent(symbol)}&as_of=${encodeURIComponent(asOf)}&portfolio=${encodeURIComponent(portfolio)}`,
      ),
    enabled: enabled && !!symbol,
  });
}

type LimitTicket = {
  symbol: string;
  side: "BUY" | "SELL";
  limit: string;
  asOf: string;
  portfolio: string;
};

/** The ticket's limit against the exchange tick grid and the API's band and best prices. */
export function useLimitCheck(tkt: LimitTicket): LimitCheck {
  const ctx = usePretradeContext(tkt.symbol, tkt.asOf, tkt.portfolio).data?.body.data;
  const symbols = useSymbols();
  return checkLimit({
    limit: tkt.limit,
    side: tkt.side,
    ticks: tickBands(symbols.data?.body.data?.find((r) => r.symbol === tkt.symbol)?.exchange),
    ceilPx: ctx?.ceil_px,
    floorPx: ctx?.floor_px,
    bestBid: ctx?.book?.bid?.[0]?.px,
    bestAsk: ctx?.book?.ask?.[0]?.px,
  });
}
