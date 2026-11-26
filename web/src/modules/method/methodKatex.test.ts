/** Fail CI if Method markdown produces KaTeX errors. */
import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";
import rehypeKatex from "rehype-katex";
import { createElement } from "react";
import viMd from "../../../content/method.vi.md?raw";
import enMd from "../../../content/method.en.md?raw";

/** Stub config placeholders so KaTeX sees concrete numbers (no yaml import in vitest). */
function stubThresholds(md: string): string {
  return md.replace(/\{\{[^}]+\}\}/g, "4");
}

function renderHtml(md: string): string {
  return renderToStaticMarkup(
    createElement(
      ReactMarkdown,
      {
        remarkPlugins: [remarkGfm, remarkMath],
        rehypePlugins: [rehypeKatex],
      },
      stubThresholds(md),
    ),
  );
}

describe("method KaTeX", () => {
  it("vi: zero .katex-error", () => {
    const html = renderHtml(viMd);
    expect(html).not.toMatch(/katex-error/);
    expect(html).not.toMatch(/Lệnh chỉ \(\)/);
    expect(html).not.toMatch(/So thực với/);
  });

  it("en: zero .katex-error", () => {
    const html = renderHtml(enMd);
    expect(html).not.toMatch(/katex-error/);
  });
});
