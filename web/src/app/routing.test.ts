import { describe, expect, it } from "vitest";
import { consolePath, parsePath } from "./routing";

describe("routing — focused order survives module switches", () => {
  it.each([
    ["front", "pretrade"],
    ["back", "blotter"],
    ["back", "portfolio"],
    ["risk", "riskOverview"],
  ] as const)("%s/%s keeps ?order=42", (ws, mid) => {
    const url = consolePath(ws, mid, { orderId: "42" });
    expect(url).toBe(`/app/${ws}/${mid}?order=42`);
    const [path, search] = url.split("?");
    expect(parsePath(path!, `?${search}`)).toEqual({
      kind: "console",
      workspace: ws,
      module: mid,
      orderId: "42",
    });
  });

  it("/app/order/:id deep link opens Back → blotter", () => {
    expect(parsePath("/app/order/47")).toEqual({
      kind: "console",
      workspace: "back",
      module: "blotter",
      orderId: "47",
    });
  });

  it("landing deep links carry session date and symbol", () => {
    expect(parsePath("/app/front/book", "?symbol=ssi&date=2026-11-16")).toEqual({
      kind: "console",
      workspace: "front",
      module: "book",
      symbol: "SSI",
      date: "2026-11-16",
    });
    expect(parsePath("/app/symbol/VNM", "?date=2026-11-16")).toEqual({
      kind: "console",
      workspace: "front",
      module: "foreign",
      symbol: "VNM",
      date: "2026-11-16",
    });
  });

  it("ignores malformed date query", () => {
    expect(parsePath("/app/front/pretrade", "?date=16/11")).toEqual({
      kind: "console",
      workspace: "front",
      module: "pretrade",
    });
  });

  it("no order → no query string", () => {
    expect(consolePath("ops", "pipeline")).toBe("/app/ops/pipeline");
    expect(parsePath("/app/ops/pipeline")).toEqual({
      kind: "console",
      workspace: "ops",
      module: "pipeline",
    });
  });
});
