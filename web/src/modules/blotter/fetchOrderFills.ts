import { apiGet } from "../../api/client";
import type { FillRow } from "./orderDetailModel";

type FillsPage = { items?: FillRow[]; order_id?: number };

/** Follow ``next_cursor`` until exhausted so the chart sees every fill. */
export async function fetchAllOrderFills(orderId: string): Promise<FillRow[]> {
  const out: FillRow[] = [];
  let cursor: string | null | undefined = undefined;
  for (let page = 0; page < 50; page += 1) {
    const qs = new URLSearchParams({ limit: "500" });
    if (cursor) qs.set("cursor", cursor);
    const { body } = await apiGet<FillsPage>(`/sim/orders/${orderId}/fills?${qs}`);
    const items = body.data?.items || [];
    out.push(...items);
    cursor = body.next_cursor;
    if (!cursor) break;
  }
  return out;
}
