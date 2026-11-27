import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiGet } from "../api/client";
import { consolePath } from "../app/routing";
import { QualityTag } from "../components/QualityTag";
import { formatClockHm } from "../format/time";
import { formatVnd } from "../format/vnd";
import { t } from "../i18n";
import type { ForeignSeriesPt } from "../modules/foreign/foreignSeries";
import type { Lang } from "../state/prefs";
import { Link } from "./Link";
import { barPaths, linePath, toValue } from "./heroSeries";

export type ForeignExample = {
  symbol?: string;
  session_date?: string;
  hhmm?: string;
  s_pos?: number;
  dnfv_vnd?: number;
  window_min?: number;
  h?: number;
};

const W = 480;
const BAR_H = 88;
const LINE_H = 72;

function fixed1(n: number | undefined, lang: Lang): string {
  if (n == null || !Number.isFinite(n)) return t(lang, "lp.noData");
  return n.toLocaleString(lang === "en" ? "en-US" : "vi-VN", {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  });
}

/** Live mini view in the hero: the module A example session, drawn from the stored series. */
export function HeroLive({
  lang,
  example,
  loading,
}: {
  lang: Lang;
  example?: ForeignExample | null;
  loading: boolean;
}) {
  const symbol = example?.symbol;
  const date = example?.session_date;
  const series = useQuery({
    queryKey: ["landing-foreign-series", date, symbol],
    queryFn: () => apiGet<{ points?: ForeignSeriesPt[] }>(`/foreign/${date}/${symbol}`),
    enabled: !!symbol && !!date,
  });
  const body = series.data?.body;
  const points = body?.data?.points;

  const drawing = useMemo(() => {
    if (!points?.length) return null;
    const net = points.map((p) => toValue(p.foreign_net));
    const sPos = points.map((p) => toValue(p.s_pos));
    if (net.every((v) => v == null) && sPos.every((v) => v == null)) return null;
    const mark = points.findIndex((p) => p.ts && formatClockHm(p.ts) === example?.hhmm);
    return {
      bars: barPaths(net, W, BAR_H),
      line: linePath(sPos, W, LINE_H, example?.h),
      markX: mark >= 0 ? ((mark + 0.5) / points.length) * W : null,
      first: formatClockHm(points[0]?.ts ?? ""),
      last: formatClockHm(points[points.length - 1]?.ts ?? ""),
    };
  }, [points, example?.hhmm, example?.h]);

  const pending = loading || (series.isLoading && !!symbol);
  const href =
    symbol && date
      ? `${consolePath("front", "foreign", { symbol })}?date=${date}`
      : consolePath("front", "foreign");

  return (
    <figure className="uc-lp-live" data-testid="lp-hero-live">
      {!drawing || !example ? (
        <p className="uc-lp-live-empty">{pending ? t(lang, "state.loading") : t(lang, "lp.noData")}</p>
      ) : (
        <>
          <figcaption className="uc-lp-live-head">
            <strong>
              {t(lang, "lp.live.title")
                .replace("{sym}", symbol ?? "")
                .replace("{d}", `${date?.slice(8, 10)}/${date?.slice(5, 7)}`)}
            </strong>
            <span>
              {t(lang, "lp.live.read")
                .replace("{hm}", example.hhmm ?? "")
                .replace("{s}", fixed1(example.s_pos, lang))
                .replace("{v}", formatVnd(example.dnfv_vnd, lang))
                .replace("{w}", String(example.window_min ?? "—"))}
            </span>
          </figcaption>

          <div className="uc-lp-live-label">
            <span>{t(lang, "lp.live.net")}</span>
            <span aria-hidden="true">
              <span className="uc-lp-key-up">▲ {t(lang, "lp.live.buy")}</span>{" "}
              <span className="uc-lp-key-down">▼ {t(lang, "lp.live.sell")}</span>
            </span>
          </div>
          <svg
            viewBox={`0 0 ${W} ${BAR_H}`}
            preserveAspectRatio="none"
            height={BAR_H}
            role="img"
            aria-label={t(lang, "lp.live.net")}
          >
            <line className="uc-lp-axis" x1={0} x2={W} y1={BAR_H / 2} y2={BAR_H / 2} />
            <path className="uc-lp-bar-up" d={drawing.bars.up} />
            <path className="uc-lp-bar-down" d={drawing.bars.down} />
            {drawing.markX != null ? (
              <line className="uc-lp-mark" x1={drawing.markX} x2={drawing.markX} y1={0} y2={BAR_H} />
            ) : null}
          </svg>

          <div className="uc-lp-live-label">
            <span>{t(lang, "lp.live.cusum").replace("{h}", fixed1(example.h, lang))}</span>
          </div>
          <svg
            viewBox={`0 0 ${W} ${LINE_H}`}
            preserveAspectRatio="none"
            height={LINE_H}
            role="img"
            aria-label={t(lang, "lp.live.cusum").replace("{h}", fixed1(example.h, lang))}
          >
            <line className="uc-lp-axis" x1={0} x2={W} y1={LINE_H - 1} y2={LINE_H - 1} />
            {drawing.line.thresholdY != null ? (
              <line
                className="uc-lp-threshold"
                x1={0}
                x2={W}
                y1={drawing.line.thresholdY}
                y2={drawing.line.thresholdY}
              />
            ) : null}
            <path className="uc-lp-line" d={drawing.line.d} />
            {drawing.markX != null ? (
              <line className="uc-lp-mark" x1={drawing.markX} x2={drawing.markX} y1={0} y2={LINE_H} />
            ) : null}
          </svg>

          <div className="uc-lp-live-times">
            <span>{drawing.first}</span>
            <span>{drawing.last}</span>
          </div>
          <div className="uc-lp-live-foot">
            <span>
              NEO <QualityTag quality={body?.quality} lang={lang} />{" "}
              <code>{(body?.engine_config_hash ?? "").slice(0, 8) || "—"}</code>
            </span>
            <Link href={href}>{t(lang, "lp.openInConsole")}</Link>
          </div>
        </>
      )}
    </figure>
  );
}
