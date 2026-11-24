/** Map NEO KRX futures codes → display labels (VN30F1M / VN30F2M). */
const FUTURES_LABEL: Record<string, string> = {
  "41I1GB000": "VN30F1M",
  "41I1GC000": "VN30F2M",
};

export function displaySymbol(symbol: string | null | undefined): string {
  if (!symbol) return "—";
  const u = String(symbol).toUpperCase();
  return FUTURES_LABEL[u] || String(symbol);
}
