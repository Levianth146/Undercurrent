/**
 * GHSA-fgmj-fm8m-jvvx guard: ECharts < 6.1.0 renders `data[i].name` as raw HTML in the
 * default tooltip of a "lines" series (XSS).
 * https://github.com/advisories/GHSA-fgmj-fm8m-jvvx
 * Upgrade to echarts ^6.1.0 before allowing these series types.
 * "lines3D" (echarts-gl) is banned by the same rule.
 */
import { describe, expect, it } from "vitest";

// Vite does not include the importing file in its own glob, so the samples below are safe.
const sources = import.meta.glob<string>("../**/*.{ts,tsx,js,jsx,mjs,cjs,json}", {
  query: "?raw",
  import: "default",
  eager: true,
});

// Any quoted literal, not only `type: "lines"`, so a type held in a variable is caught too.
const BANNED_LITERAL = /(["'`])lines(?:3D)?\1/;

describe("echarts lines series guard (GHSA-fgmj-fm8m-jvvx)", () => {
  it.each([
    `{ type: "lines" }`,
    `{ type: 'lines3D' }`,
    `{ "type": "lines" }`,
    `{ type: "lines" as const }`,
    "const kind = `lines`;",
    `type: flow ? "lines" : "line"`,
  ])("detects %s", (snippet) => {
    expect(BANNED_LITERAL.test(snippet)).toBe(true);
  });

  it.each([`{ type: "line" }`, `{ type: "line3D" }`, `const lines: string[] = [];`, `lines.join("<br/>")`])(
    "allows %s",
    (snippet) => {
      expect(BANNED_LITERAL.test(snippet)).toBe(false);
    },
  );

  it("scans the chart sources", () => {
    // Guards against a glob that silently matches nothing.
    const paths = Object.keys(sources);
    expect(paths).toContain("./surface3d.ts");
    expect(paths).toContain("../modules/book/BookPanel.tsx");
  });

  it("finds no lines or lines3D series under web/src", () => {
    const offenders = Object.entries(sources)
      .filter(([, text]) => BANNED_LITERAL.test(text))
      .map(([path]) => path);
    expect(offenders, "upgrade to echarts ^6.1.0 before allowing (GHSA-fgmj-fm8m-jvvx)").toEqual([]);
  });
});
