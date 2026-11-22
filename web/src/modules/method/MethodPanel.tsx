import { useMemo } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";
import rehypeKatex from "rehype-katex";
import rehypeSlug from "rehype-slug";
import GithubSlugger from "github-slugger";
import "katex/dist/katex.min.css";
import { PanelTitleStrip } from "../../components/PanelTitleStrip";
import { t } from "../../i18n";
import type { Lang } from "../../state/prefs";
import { fillThresholds } from "../../content/thresholds";
import viMd from "../../../content/method.vi.md?raw";
import enMd from "../../../content/method.en.md?raw";
import "./MethodPanel.css";

function plainHeadingTitle(raw: string): string {
  return raw.replace(/\$[^$]+\$/g, "").replace(/[*_`]/g, "").trim();
}

function extractH2(md: string): { id: string; title: string }[] {
  const slugger = new GithubSlugger();
  const items: { id: string; title: string }[] = [];
  const re = /^## (.+)$/gm;
  let match: RegExpExecArray | null;
  while ((match = re.exec(md)) !== null) {
    const title = plainHeadingTitle(match[1]);
    items.push({ title, id: slugger.slug(title) });
  }
  return items;
}

export function MethodPanel({ lang }: { lang: Lang }) {
  const filled = useMemo(() => {
    const raw = lang === "en" ? enMd : viMd;
    return fillThresholds(raw);
  }, [lang]);

  const toc = useMemo(() => extractH2(filled), [filled]);

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%" }} data-testid="method-panel">
      <PanelTitleStrip lang={lang} title={t(lang, "method.title")} descKey="panel.desc.method" quality="OK" />
      <div className="method-shell">
        {toc.length > 0 ? (
          <nav className="method-toc" aria-label={t(lang, "method.toc")}>
            <p className="method-toc-label">{t(lang, "method.toc")}</p>
            <ul>
              {toc.map((item) => (
                <li key={item.id}>
                  <a href={`#${item.id}`}>{item.title}</a>
                </li>
              ))}
            </ul>
          </nav>
        ) : null}
        <article className="method-body">
          <ReactMarkdown remarkPlugins={[remarkGfm, remarkMath]} rehypePlugins={[rehypeKatex, rehypeSlug]}>
            {filled}
          </ReactMarkdown>
        </article>
      </div>
    </div>
  );
}