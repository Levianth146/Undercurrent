import { Fragment, useEffect, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";
import rehypeKatex from "rehype-katex";
import rehypeSlug from "rehype-slug";
import { MethodDataFacts } from "./MethodDataFacts";
import GithubSlugger from "github-slugger";
import "katex/dist/katex.min.css";
import { apiGet } from "../../api/client";
import { PanelTitleStrip } from "../../components/PanelTitleStrip";
import { t } from "../../i18n";
import type { Lang } from "../../state/prefs";
import { fillThresholds } from "../../content/thresholds";
import viMd from "../../../content/method.vi.md?raw";
import enMd from "../../../content/method.en.md?raw";
import { highlightForSection } from "./methodHighlights";
import { PanelState } from "../../components/PanelState";
import "./MethodPanel.css";

type MethodExamples = {
  foreign_accum?: {
    symbol?: string;
    session_date?: string;
    hhmm?: string;
    s_pos?: number;
    s_neg?: number;
    z_a?: number;
    dnfv_vnd?: number;
    h?: number;
    window_min?: number;
  } | null;
  book_pull?: {
    symbol?: string;
    session_date?: string;
    ts_hcm?: string;
    side?: string;
    px?: number;
    net_cancel?: number;
    wall_qty_t0?: number;
  } | null;
  tca_order?: {
    order_id?: number;
    symbol?: string;
    IS_bps?: number;
    impact_bps?: number[] | null;
  } | null;
};

const DATA_FACTS_MARKER = "<!-- data-facts -->";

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

function fmtTy(v: number | undefined | null, lang: Lang): string {
  if (v == null || !Number.isFinite(v)) return "—";
  const ty = Math.abs(v) / 1e9;
  const loc = lang === "en" ? "en-US" : "vi-VN";
  const n = ty.toLocaleString(loc, { maximumFractionDigits: 2 });
  return lang === "en" ? `${n}bn VND` : `${n} tỷ`;
}

function MethodExamplesBlock({
  lang,
  data,
}: {
  lang: Lang;
  data: MethodExamples | undefined;
}) {
  if (!data) return null;
  const fa = data.foreign_accum;
  const bp = data.book_pull;
  const tc = data.tca_order;
  const lines: string[] = [];
  if (fa?.symbol) {
    const sp = fa.s_pos != null ? Number(fa.s_pos).toLocaleString(lang === "en" ? "en-US" : "vi-VN", { maximumFractionDigits: 1 }) : "—";
    const za = fa.z_a != null ? Number(fa.z_a).toLocaleString(lang === "en" ? "en-US" : "vi-VN", { maximumFractionDigits: 2 }) : "—";
    lines.push(
      lang === "en"
        ? `A — ${fa.symbol} ${fa.session_date} ${fa.hhmm}: stealth accumulation, S+ ${sp}, zA ${za}, ΔNFV ${fmtTy(fa.dnfv_vnd, lang)} (threshold h=${fa.h ?? 4}).`
        : `A — ${fa.symbol} ${fa.session_date} ${fa.hhmm}: tích lũy âm thầm, S+ ${sp}, zA ${za}, chênh ròng ${fmtTy(fa.dnfv_vnd, lang)} (ngưỡng h = ${fa.h ?? 4}).`,
    );
  }
  if (bp?.symbol) {
    // The SSI ticker must not read as the SSI data source.
    const symbolName = bp.symbol === "SSI" ? t(lang, "lp.mod.b.symSsi") : bp.symbol;
    const nc = bp.net_cancel != null ? Number(bp.net_cancel).toLocaleString(lang === "en" ? "en-US" : "vi-VN") : "—";
    const wq = bp.wall_qty_t0 != null ? Number(bp.wall_qty_t0).toLocaleString(lang === "en" ? "en-US" : "vi-VN") : "—";
    lines.push(
      lang === "en"
        ? `B — ${symbolName} ${bp.ts_hcm} ${bp.side} @ ${bp.px}: pull ${nc} sh on wall ${wq}.`
        : `B — ${symbolName} ${bp.ts_hcm} ${t(lang, `lp.side.${bp.side}`)} giá ${Number(bp.px).toLocaleString("vi-VN")}: rút ${nc} cp trên tường ${wq}.`,
    );
  }
  if (tc?.order_id != null) {
    const isv = tc.IS_bps != null ? Number(tc.IS_bps).toLocaleString(lang === "en" ? "en-US" : "vi-VN", { maximumFractionDigits: 2 }) : "—";
    const band =
      Array.isArray(tc.impact_bps) && tc.impact_bps.length >= 2
        ? `${Number(tc.impact_bps[0]).toLocaleString(lang === "en" ? "en-US" : "vi-VN", { maximumFractionDigits: 2 })}–${Number(tc.impact_bps[1]).toLocaleString(lang === "en" ? "en-US" : "vi-VN", { maximumFractionDigits: 2 })}`
        : "—";
    lines.push(
      lang === "en"
        ? `C — order #${tc.order_id} ${tc.symbol}: IS ${isv} bps vs forecast ${band} bps.`
        : `C — lệnh #${tc.order_id} ${tc.symbol}: chi phí thực ${isv} bps so với dải dự báo ${band} bps.`,
    );
  }
  if (lines.length === 0) return null;
  return (
    <section className="method-examples" data-testid="method-examples">
      <h2 id="vi-du-tu-du-lieu">{lang === "en" ? "Worked examples (from database)" : "Ví dụ từ dữ liệu"}</h2>
      <ul>
        {lines.map((ln) => (
          <li key={ln}>{ln}</li>
        ))}
      </ul>
    </section>
  );
}

export function MethodPanel({ lang }: { lang: Lang }) {
  const articleRef = useRef<HTMLElement>(null);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [wide, setWide] = useState(
    () => (typeof window !== "undefined" ? window.innerWidth >= 1600 : false),
  );

  const examplesQ = useQuery({
    queryKey: ["method-examples"],
    queryFn: () => apiGet<MethodExamples>("/method/examples"),
  });
  const examples = examplesQ.data?.body.data;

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
      <PanelTitleStrip
        lang={lang}
        title={t(lang, "method.title")}
        descKey="panel.desc.method"
        quality="OK"
        pending={examplesQ.isLoading}
      />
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
          {examplesQ.isLoading ? <PanelState lang={lang} kind="loading" /> : null}
          <MethodExamplesBlock lang={lang} data={examples} />
          {segments.map((seg, i) =>
            seg.type === "markdown" ? (
              // The data-facts marker is filled from the API, between the markdown around it.
              seg.text.split(DATA_FACTS_MARKER).map((text, j) => (
                <Fragment key={`md-${i}-${j}`}>
                  {j > 0 ? <MethodDataFacts lang={lang} /> : null}
                  <MethodMarkdown text={text} />
                </Fragment>
              ))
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
