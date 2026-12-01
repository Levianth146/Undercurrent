import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiGet } from "../api/client";
import { consolePath } from "../app/routing";
import type { LifecycleData, LifecycleStep } from "../app/LifecycleStrip";
import type { ModuleId } from "../app/moduleRegistry";
import { DEFAULT_WORKSPACE, type WorkspaceId } from "../app/workspaces";
import { useAppMode, visibleWorkspaces } from "../state/appMode";
import { formatBps } from "../format/bps";
import { formatPct } from "../format/pct";
import { formatQty } from "../format/qty";
import { formatClockHm } from "../format/time";
import { whenLoaded } from "../format/pending";
import { formatVnd } from "../format/vnd";
import { t } from "../i18n";
import { reasonLabel, severityLabel, stageLabel } from "../i18n/labels";
import { loadMarketing, saveMarketing } from "../state/marketing";
import type { ThemeId } from "../theme/applyTheme";
import { HeroLive, type ForeignExample } from "./HeroLive";
import { Link, go } from "./Link";
import type { Lang } from "../state/prefs";

/** The showcase order travelling through the F2B2R diagram. */
const SHOWCASE_ORDER = "42";
const STEP_ORDER = ["pretrade", "order", "fill", "tca", "position", "risk"] as const;

type LandingFacts = {
  sessions?: { collected?: number; first?: string | null; last?: string | null };
  symbols?: { equities?: number; indices?: number };
  alerts_last_session?: { session_date?: string | null; A?: number; B?: number };
  last_ingest_at?: string | null;
  locks?: { match?: number; mismatch?: number; unknown?: number; total?: number };
  engine_config_hash?: string | null;
  dq?: { session_date?: string | null; by_severity?: Record<string, number> };
  endpoints?: { method: string; path: string }[];
};

type MethodExamples = {
  foreign_accum?: ForeignExample | null;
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
    qty?: number;
    IS_bps?: number | null;
    impact_bps?: [number, number] | null;
  } | null;
};

type Health = Record<string, unknown> & {
  db_ok?: boolean;
  latest_complete_session?: string | null;
  engine_config_hash?: string | null;
  dq_status?: string;
  dq_flags?: string[];
  neo?: Record<string, unknown>;
  ssi?: Record<string, unknown>;
};

type StageRun = { session_date?: string; stage?: string; status?: string };
type PipelineData = {
  stage_runs?: StageRun[];
  locks?: { status: string }[];
};

function dm(iso: string | null | undefined): string {
  if (!iso) return "—";
  return `${iso.slice(8, 10)}/${iso.slice(5, 7)}`;
}

function dmHm(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  const day = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Ho_Chi_Minh",
    day: "2-digit",
    month: "2-digit",
  }).format(d);
  return `${day} ${formatClockHm(iso)}`;
}

function num(n: number | null | undefined, lang: Lang, digits = 1): string {
  if (n == null || !Number.isFinite(n)) return "—";
  return n.toLocaleString(lang === "en" ? "en-US" : "vi-VN", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

function band(b: unknown, lang: Lang): string {
  if (!Array.isArray(b) || b.length < 2) return "—";
  return `${formatBps(b[0] as number, lang)}–${formatBps(b[1] as number, lang)}`;
}

function useLandingScroll() {
  useEffect(() => {
    const root = document.documentElement;
    root.classList.add("uc-doc-scroll");
    return () => root.classList.remove("uc-doc-scroll");
  }, []);
}

function CopyButton({ lang, text, testId }: { lang: Lang; text: string; testId?: string }) {
  const [done, setDone] = useState(false);
  return (
    <button
      type="button"
      className="uc-lp-copy"
      data-testid={testId}
      onClick={() => {
        void navigator.clipboard?.writeText(text).then(() => {
          setDone(true);
          window.setTimeout(() => setDone(false), 1500);
        });
      }}
    >
      {done ? t(lang, "lp.copied") : t(lang, "lp.copy")}
    </button>
  );
}

function Header({
  lang,
  marketing,
  onMarketing,
  onLang,
  theme,
  onTheme,
}: {
  lang: Lang;
  marketing: boolean;
  onMarketing: (on: boolean) => void;
  onLang: (l: Lang) => void;
  theme: ThemeId;
  onTheme: (t: ThemeId) => void;
}) {
  return (
    <header className="uc-lp-header">
      <a href="/" className="uc-lp-wordmark" translate="no" onClick={(e) => go(e, "/")}>
        Undercurrent
      </a>
      <div className="uc-lp-header-actions">
        <button
          type="button"
          role="switch"
          aria-checked={marketing}
          className="uc-switch"
          onClick={() => onMarketing(!marketing)}
          data-testid="lp-marketing-toggle"
        >
          <span className="uc-switch-track" aria-hidden="true">
            <span className="uc-switch-thumb" />
          </span>
          {t(lang, "lp.marketingMode")}
        </button>
        <div className="uc-segmented" role="group" aria-label={t(lang, "menu.theme")}>
          {(["classic", "desk"] as const).map((id) => (
            <button
              key={id}
              type="button"
              aria-pressed={theme === id}
              data-active={theme === id || undefined}
              onClick={() => onTheme(id)}
              data-testid={`lp-theme-${id}`}
            >
              {t(lang, `theme.${id}`)}
            </button>
          ))}
        </div>
        <select
          value={lang}
          onChange={(e) => onLang(e.target.value as Lang)}
          aria-label={t(lang, "menu.lang")}
          data-testid="lp-lang"
        >
          <option value="vi">Tiếng Việt</option>
          <option value="en">English</option>
        </select>
        <Link href="/app" className="uc-lp-btn" testId="lp-header-console">
          {t(lang, "lp.cta.console")}
        </Link>
      </div>
    </header>
  );
}

function ProofCell({
  testId,
  label,
  value,
  sub,
}: {
  testId: string;
  label: string;
  value: string;
  sub: string;
}) {
  return (
    <div className="uc-lp-proof-cell" data-testid={testId}>
      <span className="uc-lp-proof-label">{label}</span>
      <span
        className="uc-lp-proof-value"
        data-empty={!/\d/.test(value) || undefined}
      >
        {value}
      </span>
      <span className="uc-lp-proof-sub">{sub}</span>
    </div>
  );
}

function ProofStrip({ lang, facts, loading }: { lang: Lang; facts?: LandingFacts; loading: boolean }) {
  const none = t(lang, loading ? "state.loading" : "lp.noData");
  const s = facts?.sessions;
  const sym = facts?.symbols;
  const al = facts?.alerts_last_session;
  const lk = facts?.locks;
  const symTotal = (sym?.equities ?? 0) + (sym?.indices ?? 0) || null;
  const sessions = s?.collected || null;
  // A zero count is real only for a session the active engine config can be read against.
  const alertsKnown = !!al?.session_date && !!facts?.engine_config_hash;
  const locksOk = lk && lk.total ? lk.match === lk.total : false;
  return (
    <section className="uc-lp-proof" aria-label={t(lang, "lp.proof.title")} data-testid="lp-proof">
      <ProofCell
        testId="lp-proof-sessions"
        label={t(lang, "lp.proof.sessions")}
        value={sessions != null ? String(sessions) : none}
        sub={s?.first ? `${dm(s.first)} – ${dm(s.last)}` : ""}
      />
      <ProofCell
        testId="lp-proof-symbols"
        label={t(lang, "lp.proof.symbols")}
        value={symTotal != null ? String(symTotal) : none}
        sub={
          sym && symTotal
            ? t(lang, "lp.proof.symbolsSub")
                .replace("{e}", String(sym.equities ?? 0))
                .replace("{i}", String(sym.indices ?? 0))
            : ""
        }
      />
      <ProofCell
        testId="lp-proof-alerts"
        label={
          alertsKnown
            ? t(lang, "lp.proof.alerts").replace("{d}", dm(al?.session_date))
            : t(lang, "lp.proof.alertsNoSession")
        }
        value={alertsKnown ? String((al?.A ?? 0) + (al?.B ?? 0)) : none}
        sub={
          alertsKnown
            ? t(lang, "lp.proof.alertsSub")
                .replace("{a}", String(al?.A ?? 0))
                .replace("{b}", String(al?.B ?? 0))
            : ""
        }
      />
      <ProofCell
        testId="lp-proof-ingest"
        label={t(lang, "lp.proof.ingest")}
        value={facts?.last_ingest_at ? dmHm(facts.last_ingest_at) : none}
        sub={t(lang, "lp.proof.ingestSub")}
      />
      <ProofCell
        testId="lp-proof-locks"
        label={t(lang, "lp.proof.locks")}
        value={lk?.total ? `${lk.match}/${lk.total}` : none}
        sub={lk?.total ? (locksOk ? t(lang, "lp.locks.ok") : t(lang, "lp.locks.bad")) : ""}
      />
    </section>
  );
}

function stepValue(step: LifecycleStep, lang: Lang): string {
  const s = (step.summary || {}) as Record<string, unknown>;
  switch (step.id) {
    case "pretrade":
      return `${band(s.impact_bps, lang)} bps · ${severityLabel(lang, s.overall as string)}`;
    case "order":
      return `${t(lang, `order.side.${String(s.side || "BUY")}`)} ${formatQty(s.qty as number, lang)} ${String(s.symbol || "")}`;
    case "fill":
      return t(lang, "lp.flow.fills")
        .replace("{n}", formatQty(s.fills_count as number, lang))
        .replace("{a}", formatClockHm(s.first_ts as string))
        .replace("{b}", formatClockHm(s.last_ts as string));
    case "tca":
      return `${formatBps(s.IS_bps as number, lang)} bps`;
    case "position": {
      if (s.delta_qty == null) return t(lang, "lp.noData");
      const d = Number(s.delta_qty);
      return `${d >= 0 ? "+" : ""}${formatQty(d, lang)} ${t(lang, "unit.shares")} ${String(s.symbol || "")}`;
    }
    case "risk": {
      const checks = Array.isArray(s.checks) ? (s.checks as Record<string, unknown>[]) : [];
      const c = checks[0];
      if (!c) return severityLabel(lang, s.gate_overall as string);
      return `${reasonLabel(lang, c.name as string)} ${formatPct(c.measured as number, lang, { digits: 1 })} · ${severityLabel(lang, c.severity as string)}`;
    }
    default:
      return "—";
  }
}

function FlowDiagram({
  lang,
  data,
  facts,
  loading,
  factsLoading,
}: {
  lang: Lang;
  data?: LifecycleData;
  facts?: LandingFacts;
  loading: boolean;
  factsLoading: boolean;
}) {
  const byId = new Map((data?.steps || []).map((s) => [s.id, s]));
  const steps = STEP_ORDER.map((id) => byId.get(id)).filter((s): s is LifecycleStep => !!s);
  const { publicReadonly } = useAppMode();
  const lanes: WorkspaceId[] = visibleWorkspaces(publicReadonly).map((w) => w.id);
  const lk = facts?.locks;
  const cfg = (data?.config_hash || facts?.engine_config_hash || "").slice(0, 8);
  return (
    <section className="uc-lp-section" data-testid="lp-flow">
      <h2>{t(lang, "lp.flow.title")}</h2>
      {data?.symbol && data.session_date ? (
        <p className="uc-lp-lede">
          {t(lang, "lp.flow.lede")
            .replace("{id}", SHOWCASE_ORDER)
            .replace("{sym}", data.symbol)
            .replace("{d}", dm(data.session_date))}
        </p>
      ) : null}
      {!steps.length ? (
        <p className="uc-lp-muted">{t(lang, loading ? "state.loading" : "lp.noData")}</p>
      ) : (
        <ol className="uc-lp-flow" aria-label={t(lang, "lp.flow.title")}>
          {lanes.map((ws, row) => (
            <li
              key={ws}
              className="uc-lp-lane"
              style={{ gridRow: row + 1 }}
              data-testid={`lp-lane-${ws}`}
            >
              <span className="uc-lp-lane-name">{t(lang, `ws.${ws}`)}</span>
            </li>
          ))}
          {steps.map((step, i) => {
            const mid = (step.module || "blotter") as ModuleId;
            const ws = DEFAULT_WORKSPACE[mid];
            const row = lanes.indexOf(ws) + 1;
            const href = consolePath(ws, mid, { orderId: SHOWCASE_ORDER });
            return (
              <li
                key={step.id}
                className={`uc-lp-stop${i < steps.length - 1 ? " uc-lp-stop-next" : ""}`}
                style={{ gridRow: row, gridColumn: i + 2 }}
                data-testid={`lp-stop-${step.id}`}
                data-ws={ws}
              >
                <Link href={href} className="uc-lp-stop-link">
                  <span className="uc-lp-stop-n" aria-hidden="true">
                    {i + 1}
                    <span className="uc-lp-stop-ws"> · {t(lang, `ws.${ws}`)}</span>
                  </span>
                  <span className="uc-lp-stop-label">
                    {lang === "en" ? step.label_en : step.label_vi}
                  </span>
                  <span className="uc-lp-stop-value">{stepValue(step, lang)}</span>
                </Link>
              </li>
            );
          })}
          {publicReadonly ? null : (
          <li
            className="uc-lp-stop uc-lp-stop-ops"
            style={{ gridRow: lanes.indexOf("ops") + 1, gridColumn: `2 / span ${STEP_ORDER.length}` }}
            data-testid="lp-stop-ops"
          >
            <Link href={consolePath("ops", "pipeline")} className="uc-lp-stop-link">
              <span className="uc-lp-stop-value">
                {whenLoaded(
                  lang,
                  factsLoading,
                  t(lang, "lp.flow.ops")
                    .replace("{h}", cfg || "—")
                    .replace("{m}", String(lk?.match ?? "—"))
                    .replace("{t}", String(lk?.total ?? "—"))
                    .replace(
                      "{st}",
                      lk?.total
                        ? t(lang, lk.match === lk.total ? "lp.locks.ok" : "lp.locks.bad")
                        : "",
                    ),
                )}
              </span>
            </Link>
          </li>
          )}
        </ol>
      )}
    </section>
  );
}

function ModuleCard({
  testId,
  tag,
  title,
  body,
  example,
  loading,
  href,
  lang,
}: {
  testId: string;
  tag: string;
  title: string;
  body: string;
  example: string | null;
  loading: boolean;
  href: string;
  lang: Lang;
}) {
  return (
    <article className="uc-lp-card" data-testid={testId}>
      <span className="uc-lp-card-tag">{tag}</span>
      <h3>{title}</h3>
      <p>{body}</p>
      <p className="uc-lp-example" data-testid={`${testId}-example`}>
        {example ?? t(lang, loading ? "state.loading" : "lp.noData")}
      </p>
      <Link href={href} className="uc-lp-card-link">
        {t(lang, "lp.openInConsole")}
      </Link>
    </article>
  );
}

function ModuleBlocks({
  lang,
  ex,
  life,
  exLoading,
  lifeLoading,
}: {
  lang: Lang;
  ex?: MethodExamples;
  life?: LifecycleData;
  exLoading: boolean;
  lifeLoading: boolean;
}) {
  const fa = ex?.foreign_accum;
  const bp = ex?.book_pull;
  const tc = ex?.tca_order;
  const pre = life?.steps?.find((s) => s.id === "pretrade")?.summary as Record<string, unknown> | undefined;
  const ord = life?.steps?.find((s) => s.id === "order")?.summary as Record<string, unknown> | undefined;

  const aEx = fa
    ? t(lang, "lp.mod.a.example")
        .replace("{sym}", fa.symbol || "")
        .replace("{d}", dm(fa.session_date))
        .replace("{hm}", fa.hhmm || "")
        .replace("{s}", num(fa.s_pos, lang))
        .replace("{v}", formatVnd(fa.dnfv_vnd, lang))
        .replace("{w}", String(fa.window_min ?? "—"))
    : null;
  const bEx = bp
    ? t(lang, "lp.mod.b.example")
        .replace("{sym}", bp.symbol === "SSI" ? t(lang, "lp.mod.b.symSsi") : bp.symbol || "")
        .replace("{d}", dm(bp.session_date))
        .replace("{hm}", (bp.ts_hcm || "").slice(11, 19))
        .replace("{q}", formatQty(bp.net_cancel, lang))
        .replace("{side}", t(lang, `lp.side.${bp.side === "ASK" ? "ASK" : "BID"}`))
        .replace("{px}", formatQty(bp.px, lang))
        .replace("{w}", formatQty(bp.wall_qty_t0, lang))
    : null;
  const cEx =
    pre && ord
      ? t(lang, "lp.mod.c.example")
          .replace("{sym}", String(ord.symbol || ""))
          .replace("{side}", t(lang, `order.side.${String(ord.side || "BUY")}`))
          .replace("{q}", formatQty(ord.qty as number, lang))
          .replace("{d}", dm(life?.session_date))
          .replace("{band}", band(pre.impact_bps, lang))
          .replace("{gate}", severityLabel(lang, pre.overall as string))
      : null;
  let tcaEx: string | null = null;
  if (tc && tc.IS_bps != null && Array.isArray(tc.impact_bps)) {
    const [lo, hi] = tc.impact_bps;
    const where = tc.IS_bps < lo ? "below" : tc.IS_bps > hi ? "above" : "inside";
    tcaEx = t(lang, "lp.mod.tca.example")
      .replace("{id}", String(tc.order_id))
      .replace("{sym}", tc.symbol || "")
      .replace("{is}", formatBps(tc.IS_bps, lang))
      .replace("{band}", band(tc.impact_bps, lang))
      .replace("{where}", t(lang, `lp.mod.tca.${where}`));
  }

  return (
    <section className="uc-lp-section" data-testid="lp-modules">
      <h2>{t(lang, "lp.mod.title")}</h2>
      <div className="uc-lp-cards">
        <ModuleCard
          testId="lp-mod-a"
          tag="A"
          title={t(lang, "lp.mod.a.title")}
          body={t(lang, "lp.mod.a.body")}
          example={aEx}
          loading={exLoading}
          href={
            fa
              ? `${consolePath("front", "foreign", { symbol: fa.symbol })}?date=${fa.session_date}`
              : consolePath("front", "foreign")
          }
          lang={lang}
        />
        <ModuleCard
          testId="lp-mod-b"
          tag="B"
          title={t(lang, "lp.mod.b.title")}
          body={t(lang, "lp.mod.b.body")}
          example={bEx}
          loading={exLoading}
          href={
            bp
              ? `${consolePath("front", "book")}?symbol=${bp.symbol}&date=${bp.session_date}`
              : consolePath("front", "book")
          }
          lang={lang}
        />
        <ModuleCard
          testId="lp-mod-c"
          tag="C"
          title={t(lang, "lp.mod.c.title")}
          body={t(lang, "lp.mod.c.body")}
          example={cEx}
          loading={lifeLoading}
          href={
            life?.session_date
              ? `${consolePath("front", "pretrade")}?date=${life.session_date}`
              : consolePath("front", "pretrade")
          }
          lang={lang}
        />
        <ModuleCard
          testId="lp-mod-tca"
          tag={t(lang, "lp.mod.tca.tag")}
          title={t(lang, "lp.mod.tca.title")}
          body={t(lang, "lp.mod.tca.body")}
          example={tcaEx}
          loading={exLoading}
          href={consolePath("back", "blotter", { orderId: String(tc?.order_id ?? SHOWCASE_ORDER) })}
          lang={lang}
        />
      </div>
    </section>
  );
}

function TrustBlock({
  lang,
  facts,
  loading,
}: {
  lang: Lang;
  facts?: LandingFacts;
  loading: boolean;
}) {
  const none = t(lang, loading ? "state.loading" : "lp.noData");
  const { publicReadonly } = useAppMode();
  const lk = facts?.locks;
  const sev = facts?.dq?.by_severity || {};
  // An empty tally means no DQ rows were read, not a verified clean session.
  const dqKnown = !!facts?.dq?.session_date && Object.keys(sev).length > 0;
  const hash = facts?.engine_config_hash || "";
  return (
    <section className="uc-lp-section" data-testid="lp-trust">
      <h2>{t(lang, "lp.trust.title")}</h2>
      <dl className="uc-lp-facts">
        <div data-testid="lp-trust-locks">
          <dt>{t(lang, "lp.trust.locks")}</dt>
          <dd>
            {lk?.total
              ? `${lk.match}/${lk.total} · ${lk.match === lk.total ? t(lang, "lp.locks.ok") : t(lang, "lp.locks.bad")}`
              : none}{" "}
            {publicReadonly ? null : (
              <Link href={consolePath("ops", "pipeline")}>{t(lang, "nav.pipeline")}</Link>
            )}
          </dd>
        </div>
        <div data-testid="lp-trust-hash">
          <dt>{t(lang, "lp.trust.hash")}</dt>
          <dd>
            {hash ? <code title={hash}>{hash.slice(0, 12)}</code> : none}{" "}
            {hash ? <CopyButton lang={lang} text={hash} testId="lp-copy-hash" /> : null}
          </dd>
        </div>
        <div data-testid="lp-trust-golden">
          <dt>{t(lang, "lp.trust.golden")}</dt>
          <dd>{t(lang, "lp.trust.goldenBody")}</dd>
        </div>
        <div data-testid="lp-trust-dq">
          <dt>
            {dqKnown
              ? t(lang, "lp.trust.dq").replace("{d}", dm(facts?.dq?.session_date))
              : t(lang, "lp.trust.dqNoSession")}
          </dt>
          <dd>
            {dqKnown
              ? t(lang, "lp.trust.dqBody")
                  .replace("{e}", String((sev.ERROR ?? 0) + (sev.CRITICAL ?? 0)))
                  .replace("{w}", String(sev.WARN ?? 0))
                  .replace("{i}", String(sev.INFO ?? 0))
              : none}{" "}
            {publicReadonly ? null : (
              <Link href={consolePath("ops", "dq")}>{t(lang, "nav.dq")}</Link>
            )}
          </dd>
        </div>
        <div data-testid="lp-trust-source">
          <dt>{t(lang, "lp.trust.source")}</dt>
          <dd>{t(lang, "lp.trust.sourceBody")}</dd>
        </div>
      </dl>
    </section>
  );
}

const CURL = [
  "export UC_API=http://127.0.0.1:8000",
  "export UC_API_KEY=<API_KEY>",
  `curl -s "$UC_API/v1/orders/${SHOWCASE_ORDER}/lifecycle" -H "X-API-Key: $UC_API_KEY"`,
].join("\n");

function Quickstart({ lang }: { lang: Lang }) {
  return (
    <section className="uc-lp-section" data-testid="lp-quickstart">
      <h2>{t(lang, "lp.quick.title")}</h2>
      <p className="uc-lp-lede">{t(lang, "lp.quick.lede")}</p>
      <div className="uc-lp-code">
        <pre data-raw="true" translate="no">
          {CURL}
        </pre>
        <CopyButton lang={lang} text={CURL} testId="lp-copy-curl" />
      </div>
    </section>
  );
}

function MarketingPage({ lang }: { lang: Lang }) {
  const { publicReadonly } = useAppMode();
  const facts = useQuery({
    queryKey: ["landing-facts"],
    queryFn: () => apiGet<LandingFacts>("/landing"),
  });
  const life = useQuery({
    queryKey: ["order-lifecycle", SHOWCASE_ORDER, 0],
    queryFn: () => apiGet<LifecycleData>(`/orders/${SHOWCASE_ORDER}/lifecycle`),
  });
  const ex = useQuery({
    queryKey: ["method-examples"],
    queryFn: () => apiGet<MethodExamples>("/method/examples"),
  });
  const f = facts.data?.body.data;
  const l = life.data?.body.data;
  return (
    <main id="lp-main" data-testid="lp-marketing">
      <section className="uc-lp-hero">
        <div className="uc-lp-hero-copy">
          <h1>{t(lang, "lp.hero.title")}</h1>
          <p className="uc-lp-sub">{t(lang, "lp.hero.sub")}</p>
          <div className="uc-lp-ctas">
            <Link href="/app" className="uc-lp-btn uc-lp-btn-primary" testId="lp-cta-console">
              {t(lang, "lp.cta.console")}
            </Link>
            {publicReadonly ? null : (
              <Link href={consolePath("ops", "method")} className="uc-lp-btn" testId="lp-cta-method">
                {t(lang, "lp.cta.method")}
              </Link>
            )}
          </div>
        </div>
        <HeroLive lang={lang} example={ex.data?.body.data?.foreign_accum} loading={ex.isLoading} />
      </section>
      <ProofStrip lang={lang} facts={f} loading={facts.isLoading} />
      <FlowDiagram
        lang={lang}
        data={l}
        facts={f}
        loading={life.isLoading}
        factsLoading={facts.isLoading}
      />
      <ModuleBlocks
        lang={lang}
        ex={ex.data?.body.data}
        life={l}
        exLoading={ex.isLoading}
        lifeLoading={life.isLoading}
      />
      <TrustBlock lang={lang} facts={f} loading={facts.isLoading} />
      <Quickstart lang={lang} />
      <section className="uc-lp-closing" data-testid="lp-closing">
        <h2>{t(lang, "lp.closing.title")}</h2>
        <div className="uc-lp-ctas">
          <Link href="/app" className="uc-lp-btn uc-lp-btn-primary">
            {t(lang, "lp.cta.console")}
          </Link>
          {publicReadonly ? null : (
            <Link href={consolePath("ops", "method")} className="uc-lp-btn">
              {t(lang, "lp.cta.method")}
            </Link>
          )}
        </div>
      </section>
    </main>
  );
}

function healthSummary(h?: Health): Record<string, unknown> | null {
  if (!h) return null;
  return {
    db_ok: h.db_ok,
    latest_complete_session: h.latest_complete_session,
    dq_status: h.dq_status,
    dq_flags: h.dq_flags,
    engine_config_hash: h.engine_config_hash ? String(h.engine_config_hash).slice(0, 12) : null,
    neo: h.neo,
    ssi: h.ssi,
  };
}

function PlainPage({ lang }: { lang: Lang }) {
  const { publicReadonly } = useAppMode();
  const facts = useQuery({
    queryKey: ["landing-facts"],
    queryFn: () => apiGet<LandingFacts>("/landing"),
  });
  const health = useQuery({
    queryKey: ["landing-health"],
    queryFn: () => apiGet<Health>("/health"),
  });
  const pipe = useQuery({
    queryKey: ["landing-pipeline"],
    queryFn: () => apiGet<PipelineData>("/pipeline?limit=60"),
    enabled: !publicReadonly,
  });
  const eps = facts.data?.body.data?.endpoints || [];
  const hs = healthSummary(health.data?.body.data);
  const runs = pipe.data?.body.data?.stage_runs || [];
  const bySession = new Map<string, Record<string, string>>();
  for (const r of runs) {
    if (!r.session_date || !r.stage) continue;
    const row = bySession.get(r.session_date) || {};
    row[r.stage] = r.status || "";
    bySession.set(r.session_date, row);
  }
  const locks = pipe.data?.body.data?.locks || [];
  const lockMatch = locks.filter((x) => x.status === "match").length;
  return (
    <main id="lp-main" className="uc-lp-plain" data-testid="lp-plain">
      <h1>{t(lang, "lp.plain.title")}</h1>
      <p data-testid="lp-plain-source">{t(lang, "lp.trust.sourceBody")}</p>
      <p>
        <Link href="/app" testId="lp-plain-console">
          {t(lang, "lp.cta.console")}
        </Link>
      </p>
      <section data-testid="lp-plain-endpoints">
        <h2>{t(lang, "lp.plain.endpoints")}</h2>
        <ul className="uc-lp-endpoints" data-raw="true" translate="no">
          {eps.map((e) => (
            <li key={e.path}>
              <code>
                {e.method} {e.path}
              </code>
            </li>
          ))}
        </ul>
      </section>
      <section data-testid="lp-plain-health">
        <h2>{t(lang, "lp.plain.health")}</h2>
        <pre data-raw="true" translate="no">
          {hs ? JSON.stringify(hs, null, 2) : t(lang, health.isLoading ? "state.loading" : "lp.noData")}
        </pre>
      </section>
      {publicReadonly ? null : (
      <section data-testid="lp-plain-pipeline">
        <h2>{t(lang, "lp.plain.pipeline")}</h2>
        <p>
          {locks.length
            ? t(lang, "lp.plain.locks")
                .replace("{m}", String(lockMatch))
                .replace("{t}", String(locks.length))
            : t(lang, pipe.isLoading ? "state.loading" : "lp.noData")}
        </p>
        <table className="uc-lp-table">
          <thead>
            <tr>
              <th>{t(lang, "context.date")}</th>
              <th>{t(lang, "pipeline.stage.ssi")}</th>
              <th>{t(lang, "pipeline.stage.ingest")}</th>
              <th>{t(lang, "pipeline.stage.engine")}</th>
            </tr>
          </thead>
          <tbody>
            {[...bySession.entries()].map(([d, row]) => (
              <tr key={d}>
                <td>{d}</td>
                <td>{row.ssi ? stageLabel(lang, row.ssi) : t(lang, "lp.noData")}</td>
                <td>{row.ingest ? stageLabel(lang, row.ingest) : t(lang, "lp.noData")}</td>
                <td>{row.engine ? stageLabel(lang, row.engine) : t(lang, "lp.noData")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      )}
    </main>
  );
}

/** Public landing at "/": Marketing Mode (default) or plain facts. Read-only, real API data only. */
export function LandingPage({
  lang,
  onLang,
  theme,
  onTheme,
}: {
  lang: Lang;
  onLang: (l: Lang) => void;
  theme: ThemeId;
  onTheme: (t: ThemeId) => void;
}) {
  useLandingScroll();
  const [marketing, setMarketing] = useState(() => loadMarketing());
  const onMarketing = (on: boolean) => {
    setMarketing(on);
    saveMarketing(on);
  };
  return (
    <div className="uc-lp" data-testid="landing" data-marketing={marketing ? "on" : "off"}>
      <a href="#lp-main" className="uc-lp-skip">
        {t(lang, "lp.skip")}
      </a>
      <Header
        lang={lang}
        marketing={marketing}
        onMarketing={onMarketing}
        onLang={onLang}
        theme={theme}
        onTheme={onTheme}
      />
      {marketing ? <MarketingPage lang={lang} /> : <PlainPage lang={lang} />}
      <footer className="uc-lp-footer">{t(lang, "disclaimer.footer")}</footer>
    </div>
  );
}
