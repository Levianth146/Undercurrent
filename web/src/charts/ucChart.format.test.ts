import { describe, expect, it } from "vitest";
import {
  axisUnit,
  bareSeriesName,
  compactAxisNumber,
  formatAxisNumber,
  formatGmt7Hm,
  valueAxisMinInterval,
  type AxisNumberKind,
  type CompactLang,
} from "./ucChart";

function uniqueTickLabels(values: number[], kind: AxisNumberKind, lang: CompactLang = "vi") {
  return values.map((v) => formatAxisNumber(v, kind, lang));
}

function assertAdjacentUnique(labels: string[]) {
  for (let i = 1; i < labels.length; i++) {
    expect(labels[i]).not.toBe(labels[i - 1]);
  }
}

describe("formatAxisNumber", () => {
  it("formats integer VND price without compaction", () => {
    expect(formatAxisNumber(27350, "price", "vi")).toBe("27.350");
  });

  it("formats fractional index with locale decimals", () => {
    const s = formatAxisNumber(1790.26, "index", "vi");
    expect(s).toMatch(/1\.790/);
    expect(s).toMatch(/,26/);
  });

  it("keeps VN30-like index ticks unique", () => {
    const ticks = [1780, 1785, 1790, 1795, 1800];
    const labels = uniqueTickLabels(ticks, "index", "vi");
    expect(new Set(labels).size).toBe(ticks.length);
    assertAdjacentUnique(labels);
  });

  it("keeps book price ticks unique (no nghìn collapse)", () => {
    const ticks = [27340, 27345, 27350, 27355, 27360];
    const labels = uniqueTickLabels(ticks, "price", "vi");
    expect(new Set(labels).size).toBe(ticks.length);
    assertAdjacentUnique(labels);
  });

  it("compacts large VND notionals", () => {
    const s = formatAxisNumber(52800000000, "vnd", "vi");
    expect(s).toMatch(/52[,.]8\s*tỷ/);
  });

  it("compacts volume and frame counts only at ≥1e6", () => {
    expect(formatAxisNumber(1_700_000, "volume", "vi")).toMatch(/1[,.]7\s*tr/);
    expect(formatAxisNumber(1_700_000, "count", "en")).toMatch(/1\.7\s*M/);
    expect(formatAxisNumber(999_999, "count", "vi")).not.toMatch(/tr|nghìn/);
    expect(formatAxisNumber(1800, "count", "vi")).toBe("1.800");
  });

  it("never compacts price or index under 1e6", () => {
    expect(formatAxisNumber(1800, "index", "vi")).not.toMatch(/nghìn|tr|tỷ/);
    expect(formatAxisNumber(27350, "price", "vi")).toBe("27.350");
    expect(formatAxisNumber(27350, "price", "vi")).not.toMatch(/nghìn/);
  });

  it("formats bps with two decimal places", () => {
    expect(formatAxisNumber(14.01, "bps", "vi")).toBe("14,01");
    expect(formatAxisNumber(14.01, "bps", "en")).toBe("14.01");
  });

  it("compactAxisNumber alias matches vnd kind", () => {
    expect(compactAxisNumber(52800000000, "vi")).toBe(formatAxisNumber(52800000000, "vnd", "vi"));
  });

  it("rejects equal adjacent tick labels for dense price ranges", () => {
    const ticks = Array.from({ length: 6 }, (_, i) => 27000 + i * 50);
    assertAdjacentUnique(uniqueTickLabels(ticks, "price", "vi"));
  });

  it("sets minInterval so price/index ticks cannot collapse", () => {
    expect(valueAxisMinInterval("price")).toBe(1);
    expect(valueAxisMinInterval("index")).toBe(0.01);
    expect(valueAxisMinInterval("vnd")).toBeUndefined();
  });

  it("formats index ticks that would previously all show 1,8 nghìn", () => {
    const ticks = [1790, 1790.5, 1791, 1791.5, 1792];
    const labels = uniqueTickLabels(ticks, "index", "vi");
    for (const l of labels) {
      expect(l).not.toMatch(/nghìn|tr|tỷ/);
    }
    assertAdjacentUnique(labels);
  });

  it("rounds fractional price for axisPointer (no en-US 21,738.35)", () => {
    expect(formatAxisNumber(21738.35, "price", "vi")).toBe("21.738");
    expect(formatAxisNumber(38728.32, "volume", "vi")).toBe("38.728");
  });
});

describe("bareSeriesName + axisUnit", () => {
  it("strips parenthetical unit so tooltip appends once", () => {
    expect(bareSeriesName("Giá (VND)")).toBe("Giá");
    expect(bareSeriesName("Price (VND)")).toBe("Price");
    expect(bareSeriesName("Giá khớp")).toBe("Giá khớp");
    expect(axisUnit("price", "vi")).toBe("VND");
  });
});

describe("formatGmt7Hm", () => {
  it("formats epoch ms as HH:mm Asia/Ho_Chi_Minh", () => {
    // 2026-11-20 07:30:00 UTC = 14:30 GMT+7
    const ms = Date.UTC(2026, 10, 20, 7, 30, 0);
    expect(formatGmt7Hm(ms)).toBe("14:30");
  });
});
