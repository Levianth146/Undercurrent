import { useEffect, useMemo, useRef, useState } from "react";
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
import { highlightForSection } from "./methodHighlights";
import "./MethodPanel.css";

const DETAILS_RE =
  /<details>\s*<summary>([\s\S]*?)<\/summary>\s*([\s\S]*?)<\/details>/gi;

type MdSegment = { type: "markdown"; text: string };
type DetailsSegment = { type: "details"; summary: string; body: string };
type Segment = MdSegment | DetailsSegment;

function plainHeadingTitle(raw: string): string {
  return raw.replace(/\$[^$]+\$/g, "").replace(/[*_`]/g, "").trim();
}

function splitDetailsSegments(md: string): Segment[] {
  const segments: Segment[] = [];
  let last = 0;
  DETAILS_RE.lastIndex = 0;
  let match: RegExpExecArray | null;
  while ((match = DETAILS_RE.exec(md)) !== null) {
    if (match.index > last) {
      segments.push({ type: "markdown", text: md.slice(last, match.index) });
    }
    segments.push({
      type: "details",
      summary: match[1].trim(),
      body: match[2].trim(),
    });
    last = DETAILS_RE.lastIndex;
  }
  if (last < md.length) {
    segments.push({ type: "markdown", text: md.slice(last) });
  }
  return segments.length > 0 ? segments : [{ type: "markdown", text: md }];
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

const mdPlugins = [remarkGfm, remarkMath];
const rehypePlugins = [rehypeKatex, rehypeSlug];

function MethodMarkdown({ text }: { text: string }) {
  return (
    <ReactMarkdown remarkPlugins={mdPlugins} rehypePlugins={rehypePlugins}>
      {text}
    </ReactMarkdown>
  );
}

export function MethodPanel({ lang }: { lang: Lang }) {
  const articleRef = useRef<HTMLElement>(null);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [wide, setWide] = useState(
    () => (typeof window !== "undefined" ? window.innerWidth >= 1600 : false),
  );

  const filled = useMemo(() => {
    const raw = lang === "en" ? enMd : viMd;
    return fillThresholds(raw);
  }, [lang]);

  const segments = useMemo(() => splitDetailsSegments(filled), [filled]);
  const toc = useMemo(() => extractH2(filled), [filled]);

  useEffect(() => {
    const onResize = () => setWide(window.innerWidth >= 1600);
    onResize();
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);

  useEffect(() => {
    const root = articleRef.current;
    if (!root) return;

    const headings = [...root.querySelectorAll("h2[id]")] as HTMLElement[];
    if (headings.length === 0) {
      setActiveId(null);
      return;
    }

    const pickActive = (entries: IntersectionObserverEntry[]) => {
      const visible = entries
        .filter((e) => e.isIntersecting && e.target instanceof HTMLElement)
        .sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top);
      if (visible.length > 0) {
        setActiveId(visible[0].target.id);
      }
    };

    const observer = new IntersectionObserver(pickActive, {
      root,
      rootMargin: "-12% 0px -72% 0px",
      threshold: [0, 0.1, 0.5, 1],
    });

    headings.forEach((h) => observer.observe(h));
    const first = headings[0]?.id;
    if (first) setActiveId((prev) => prev ?? first);

    return () => observer.disconnect();
  }, [filled, segments]);

  const activeTitle = toc.find((x) => x.id === activeId)?.title || activeId;
  const highlight = highlightForSection(activeTitle || activeId);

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
                  <a
                    href={`#${item.id}`}
                    className={activeId === item.id ? "is-active" : undefined}
                    aria-current={activeId === item.id ? "location" : undefined}
                  >
                    {item.title}
                  </a>
                </li>
              ))}
            </ul>
          </nav>
        ) : null}
        <article ref={articleRef} className="method-body">
          {segments.map((seg, i) =>
            seg.type === "markdown" ? (
              <MethodMarkdown key={`md-${i}`} text={seg.text} />
            ) : (
              <details key={`det-${i}`} className="method-details">
                <summary>{seg.summary}</summary>
                <div className="method-details-body">
                  <MethodMarkdown text={seg.body} />
                </div>
              </details>
            ),
          )}
        </article>
        {wide ? (
          <aside className="method-rail" data-testid="method-highlight-rail" aria-label={highlight.title[lang]}>
            <p className="method-rail-label">{lang === "en" ? "Highlights" : "Điểm nhấn"}</p>
            <strong className="method-rail-title">{highlight.title[lang]}</strong>
            <ul>
              {highlight.bullets.map((b, i) => (
                <li key={i}>{b[lang]}</li>
              ))}
            </ul>
          </aside>
        ) : null}
      </div>
    </div>
  );
}
