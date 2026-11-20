import { describe, expect, it } from "vitest";
import fixture from "./fixtures/order_42_detail.json";
import {
  buildOrderDetailModel,
  resolveForecastBps,
  sumFillFees,
} from "./orderDetailModel";

describe("orderDetailModel (order 42 fixture)", () => {
  const fills = fixture.fills;
  const tca = fixture.tca;
  const pretrade = fixture.pretrade;

  it("uses attached pretrade impact_bps when TCA forecast is [0,0]", () => {
    expect(tca.forecast_impact_bps).toEqual([0.0, 0.0]);
    expect(resolveForecastBps(pretrade, tca)).toEqual([16.18, 30.35]);
  });

  it("sums fill fees for Fee VND", () => {
    const fee = sumFillFees(fills);
    expect(fee).toBeCloseTo(fixture.expected.fee_vnd_sum, 0);
  });

  it("builds detail model with forecast band and fee", () => {
    const m = buildOrderDetailModel(fills, tca, pretrade);
    expect(m.forecast_bps).toEqual([16.18, 30.35]);
    expect(m.fee_vnd).toBeCloseTo(fixture.expected.fee_vnd_sum, 0);
    expect(m.cum_qty[m.cum_qty.length - 1]).toBe(fixture.expected.filled_qty);
    expect(m.arrival_px).toBe(248050);
    expect(m.avg_px).toBeCloseTo(248397.52, 1);
    expect(m.fills.length).toBeGreaterThan(10);
  });

  it("last cumulative time-series point equals 40300", () => {
    const m = buildOrderDetailModel(fills, tca, pretrade);
    expect(m.cum_qty_series.length).toBeGreaterThan(0);
    const last = m.cum_qty_series[m.cum_qty_series.length - 1]!;
    expect(last[1]).toBe(40300);
    // Last fill ~14:03 ICT (fixture lands 14:03–14:04)
    const parts = new Intl.DateTimeFormat("en-GB", {
      timeZone: "Asia/Ho_Chi_Minh",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    }).formatToParts(new Date(last[0]));
    const g = (ty: string) => parts.find((p) => p.type === ty)?.value ?? "";
    const clock = `${g("hour")}:${g("minute")}`;
    expect(["14:03", "14:04"]).toContain(clock);
  });
});
