# Limitations

[🇻🇳 Tiếng Việt](LIMITATIONS.md) · 🇬🇧 English

Limitations are kept next to the results they affect. Results are *indications*, not proof: with few sessions and a 3-level book, small-sample caveats always apply.

> **An academic analysis tool, not investment advice.** No real orders are ever placed.

**How to read this page.** Each item states *what is limited*, *how it affects results*, and *what would fix it*. Items marked **[next]** are planned work. Items marked **[inherent]** come from the data and cannot be fixed in software.

## At a glance

| # | Area | Limitation | Kind |
|---|---|---|---|
| 1 | Data | Few recorded sessions: statistics are small-sample | [next] more sessions |
| 2 | Data | Order book has only 3 visible levels, as snapshots | [inherent] |
| 3 | Data | Trade side is approximated | [inherent] |
| 4 | Module A | Baseline is always same-session (`WARMUP_SAME_SESSION`) | **[next]** |
| 5 | Module A | Whole-day net foreign value is provisional until SSI settles | by design |
| 6 | Module B | `LIQUIDITY_TRAP` is an indication, not proof of spoofing | by design |
| 7 | Module B | Several detection details (latency, censoring, REPRICE inference) | by design |
| 8 | Module C | κ not calibrated on own executions | [next] |
| 9 | Module C | Flat volume profile while < 5 prior sessions | [next] |
| 10 | Simulation | Taker-only, no queue position, open-loop (TCA biased low) | by design |
| 11 | Fees | Fee rates are placeholders | [next] before real use |
| 12 | SSI | Corporate-action rewrite detection has gaps | known |
| 13 | Bars | Bar flows are not the full-day total; no real counter reset observed | known |
| 14 | Web | Two deferred dependency advisories (ECharts, KaTeX) | deferred |

---

## 1. Data

### 1.1 Few sessions
- **Limit:** N recorded sessions (10 are locked, 2026-11-16 to 2026-11-30). Baselines and event-study samples are small.
- **Effect:** results are indicative, not statistically conclusive. Always report n, medians and intervals; say "indication", not "proof".
- **Fix:** keep collecting; widen the validation window.

### 1.2 Order book: 3 levels, snapshots
- **Limit:** only 3 visible levels, taken as snapshots. Order-by-order events, hidden/iceberg orders, and removals outside the visible window are unobservable.
- **Effect:** affects every book metric (FORMULAS §B6–B11). A wall's cancellation cannot be traced to a participant.
- **Kind:** [inherent] to the NEO feed.

### 1.3 Trade side attribution
- **Limit:** trade side is approximate (Lee–Ready on snapshots). NEO often publishes `cum_vol` before the book that reflects those trades; §B5 uses a virtual book so delayed book updates are not booked as cancels.
- **Effect:** per-level execution allocation is approximate; an unexplained interval is `AMBIGUOUS_EXEC` and books no cancellations.

### 1.4 Foreign-flow data
- **Limit:** provider definitions and latency may differ; if polled via REST it is near-real-time (~15 s).

---

## 2. Module A: foreign flow

### 2.1 The baseline is always same-session  **[next]**
- **Limit:** the engine passes no prior-session ΔNFV or FShare samples to Module A, so the §A9 same-slot baseline over prior sessions is never used. (§A9 allows the same-session fallback only when there are fewer than 5 prior sessions.)
- **Effect:** `zA` and the FShare percentile compare a bar with the same-session history, not with the same time of day on earlier sessions. Every such alert carries `WARMUP_SAME_SESSION` and severity is capped at INFO. One early bar can shift later `zA` for the rest of the day.
- **Fix:** feed prior-session samples into Module A. This **changes Module A outputs**, so it needs a logic-version bump and a re-lock.

### 2.2 Other notes
- ΔNFV uses F003 bar Δvol × VWAP only (NEO foreign value fields are ignored).
- Cold start: `WARMUP_SAME_SESSION` / `SIGMA_FROM_DAILY` cap severity.
- Room values are as of each bar (`foreign-flow-v6`): only updates received before the bar end, empty until the first one, never carried from a prior session.
- Whole-day net foreign value is PROVISIONAL until SSI daily settles.
- Futures foreign flow is explanation context only, never a trigger.

---

## 3. Module B: book integrity

- **`LIQUIDITY_TRAP` is descriptive**, a "phantom-liquidity indication" rule (pulls + zCR), not proof of spoofing.
- Warm-up or degenerate baselines suppress or downgrade the flag.
- Futures emit book metrics but never traps or events.
- Resilience τ is censored at 120 s or at the end of the continuous phase.
- §B8a `STALE_BOOK` needs a one-snapshot look-ahead, so detection latency is about one equity snapshot.
- Pulls use net cancel + next-snapshot confirmation, so replica flicker does not accumulate gross removals.
- §B8 REPRICE is inferred from same-side aggressive quantity appearing; it cannot distinguish the same participant moving from a new order arriving.
- L1 / `at_touch` events measure cancel-at-touch, not "wall yanked as price approaches".
- `MULTI_LEVEL_PULL` is a summary only (experimental, off by default) and does not feed §B11, because NEO's interleaved book states make multi-level attribution unreliable.

---

## 4. Module C: pre-trade

- **Impact model:** square-root law with a literature κ range, **not calibrated on our own executions** **[next]**. The visible-book walk covers only 3 levels.
- **Schedule:** when fewer than 5 prior F003 sessions exist for a symbol, the schedule uses a **flat** ADV20/225 profile (`FLAT_PROFILE`). Real intraday volume is U-shaped; SSI 1-minute volumes may later backfill this.
- **Fees and taxes:** `configs/fees.yaml` rates are placeholders citing the shape of the VPBankS NEO retail schedule (broker fee + 0.1% sell tax). **Replace them with the published schedule before any non-demo use.**

---

## 5. Simulation and TCA

- **Taker-only fills**, no queue position, no market reaction to our own simulated orders.
- **Open-loop TCA bias (FORMULAS §S4):** replay does not move later market prices, so realised IS lacks permanent impact and is biased **low** versus the square-root forecast (which includes it). Virtual-book depletion is the only feedback modelled. Accuracy tables must carry this caveat and label coverage/bias accordingly.

---

## 6. SSI history

**`CORPORATE_ACTION_REBASE` detection has gaps.**

- A rewrite is detected only on refetched rows (≥ 2 closes moved by one factor), or from a new row's reference price on HOSE/HNX when the gap exceeds max(0.3%, 1.5 ticks) against the immediately preceding session.
- Smaller actions on rows never refetched, UPCoM actions and late-published sessions can be missed; stored history that is never refetched can stay on an old price basis.
- While a symbol's rebase marker is open (an incomplete or interrupted full-history fetch), ingest applies none of the rows fetched for it, so its daily history stops updating and the cycle stays not clean until a full refetch commits.
- If a fetch fails after returning only one rewritten close, that row is treated as an ordinary correction.

---

## 7. Bars and counters

- **Bar flows (`bars-v2`, FORMULAS §0.4a):** for each symbol and session, Σ of bar flows (volume, value, foreign buy and sell quantity, 15 s and 60 s) equals the change of the exchange running totals over continuous trading. This was checked on the nine sessions 2026-11-16 → 27 (`tests/integration/test_bar_flow_acceptance.py`, slow).
- **It is not the full-day total:** ATO (the seed), ATC, put-through and post-close volume are in no bar.
- Changes published during lunch land in the first afternoon bar with a frame of that symbol, which can make that bar look larger.
- A foreign side's first non-null value is a seed and is not booked; `FOREIGN_SEED_LATE` reports only the first sighting per symbol, not a second side that appears later.
- Foreign VND is shares × last price, not the NEO value fields.
- **Real counter resets:** none occurred in those nine sessions, so the reset rule is tested on synthetic data only, and a real reset is confirmed only after 20 low frames and 60 s. Frames whose total volume went backwards are dropped earlier (`STALE_REGRESS`, against the session maximum), so a real reset of total volume would not reach the bar builder: the symbol would stop updating until its volume passed the old maximum.

---

## 8. Deferred dependency advisories (web)

### ECharts XSS, [GHSA-fgmj-fm8m-jvvx](https://github.com/advisories/GHSA-fgmj-fm8m-jvvx)
Moderate; `echarts` < 6.1.0, installed 5.6.0; `npm audit` still reports it.

- **Why not reachable:** it needs a `lines` series with a tooltip, no custom `tooltip.formatter`, and HTML in `series.data[i].name`. No source under `web/src` uses a `lines` series (or `lines3D`, banned by the same rule). The vulnerable code is still in the built bundle; `web/src/charts/echartsSeriesGuard.test.ts` fails if either type appears as a quoted literal. It does not detect a type name assembled at run time or received from data.
- **Exit condition:** upgrade to `echarts` ^6.1.0 (a major version: check every chart, including the 3D surfaces) before using either series type; the guard can then be removed.

### KaTeX trust bypass, [GHSA-238p-pmpm-9mq7](https://github.com/advisories/GHSA-238p-pmpm-9mq7)
Low; `katex` < 0.18.2. The direct `katex` is 0.19.1 (the app imports its CSS), but `rehype-katex` and `micromark-extension-math` require `^0.16.0`, so the bundle renders formulas with 0.16.47. `npm audit` also lists `rehype-katex`, `remark-math` and `micromark-extension-math` for this.

- **Why not reachable:** exploitation needs a separate prototype-pollution flaw, and we know of none in the app. The only formula input is the bundled `web/content/method.{vi,en}.md`, filled from the bundled `configs/analytics.yaml` and `configs/limits.yaml`; API and user text never reach the Markdown renderer, the app sets no `trust` option, and these sources use no `\href`, `\url`, `\includegraphics` or `\html*` command. KaTeX output is not separately sanitised, so these conditions are what the deferral rests on.
- **Exit condition:** `rehype-katex` and `micromark-extension-math` releases that accept `katex` ≥ 0.18.2, or an npm override verified on the Method page. Resolve before the Markdown renderer takes any text that is not bundled with the app.
