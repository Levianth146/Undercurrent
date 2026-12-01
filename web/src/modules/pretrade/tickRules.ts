import { load as loadYaml } from "js-yaml";
import marketRulesRaw from "../../../../configs/market_rules.yaml?raw";
import type { TickBand } from "./limitCheck";

const TICKS = (loadYaml(marketRulesRaw) as { tick_size: Record<string, unknown> }).tick_size;

export function tickBands(exchange: string | null | undefined): TickBand[] | null {
  const bands = exchange ? TICKS[exchange] : undefined;
  return Array.isArray(bands) ? (bands as TickBand[]) : null;
}
