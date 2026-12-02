# The Financial Logic of Undercurrent

[🇻🇳 Tiếng Việt](FINANCE_LOGIC.md) · 🇬🇧 English

This document explains **why** Undercurrent's numbers mean something, in plain words and with hand-worked examples. You do not need prior knowledge of statistics or market microstructure.

- Need the exact formula down to boundary conditions: [`FORMULAS.md`](FORMULAS.md) (English, the source of truth; the code matches that file).
- Need to know which buttons to press: [`USER_GUIDE.en.md`](USER_GUIDE.en.md).
- Need to know what it cannot do yet: [`LIMITATIONS.en.md`](LIMITATIONS.en.md).

> **An academic analysis tool, not investment advice.** Every number below is an *indication*; none is a price forecast or proof of manipulation.

**Example convention.** Examples labelled *(assumed)* use invented numbers to illustrate the arithmetic. Examples labelled *(real data)* come from the project's test fixtures (VIC, session 2026-11-16).

---

## Contents

1. [The big picture](#1-the-big-picture)
2. [Vietnamese market rules](#2-vietnamese-market-rules)
3. [From raw messages to bars](#3-from-raw-messages-to-bars)
4. [The statistical toolkit](#4-the-statistical-toolkit)
5. [Module A: foreign flow](#5-module-a-foreign-flow)
6. [Module B: book integrity](#6-module-b-book-integrity)
7. [Module C: impact and the limit gate](#7-module-c-impact-and-the-limit-gate)
8. [Simulated execution and TCA](#8-simulated-execution-and-tca)
9. [Portfolio risk](#9-portfolio-risk)
10. [Futures basis](#10-futures-basis)
11. [NEO vs SSI reconciliation](#11-neo-vs-ssi-reconciliation)
12. [Where the thresholds come from](#12-where-the-thresholds-come-from)
13. [How to read a signal correctly](#13-how-to-read-a-signal-correctly)
14. [Glossary](#14-glossary)
15. [References](#15-references)

---

## 1. The big picture

Three questions, each resting on a different layer of data:

```text
  Data                            Question                         Result
  ─────────────────────────────   ───────────────────────────    ─────────────────────────
  Foreign buy/sell volume         A. Quiet foreign accumulation?   Classification + alert
  (cumulative over time)                                           (STEALTH, AGGRESSIVE, …)

  3-level book + trades           B. Is the book phantom?          PULL, SWEEP, LIQUIDITY_TRAP
  (consecutive snapshots)

  Book + daily history            C. What does a large order       Cost range, time,
  + portfolio + limits               cost?                         PASS/WARN/REJECT
```

Three principles shared by every formula:

1. **No look-ahead.** A value at time *t* uses only data with time ≤ *t*. Baselines use only *prior* sessions.
2. **Missing says missing.** If a denominator is 0 or an input is absent, the result is "none" with a reason flag, never 0.
3. **Compute only when the book means something.** ATO, ATC, put-through and the lunch break are excluded (see section 2).

---

## 2. Vietnamese market rules

Configured in `configs/market_rules.yaml`, never hard-coded. If NEO supplies a field (ceiling/floor price, session status) it takes precedence; computed values serve only as a cross-check.

| Item | HOSE | HNX | UPCoM |
|---|---|---|---|
| Tick size | < 10,000: 10 · 10,000 to under 50,000: 50 · ≥ 50,000: 100 (VND) | 100 | 100 |
| Board lot | 100 shares | 100 | 100 |
| Price band around the reference price | ±7% | ±10% | ±15% |

**Ceiling and floor:** `ceiling = round down to tick of (reference × (1 + band))`, `floor = round up to tick of (reference × (1 − band))`.

**Phases in a day (HOSE):**

```text
09:00        09:15                    11:30      13:00            14:30   14:45   15:00
 │── ATO ──│───── Continuous ─────────│─ lunch ─│─ Continuous ────│─ ATC ─│─ PT ─│
```

- **ATO / ATC:** opening/closing periodic auctions. The book then shows only indicative prices.
- **Put-through (PT):** negotiated trades that bypass the continuous book.
- VN30F futures: ATO 08:45–09:00, continuous 09:00–11:30 and 13:00–14:30, ATC 14:30–14:45; tick 0.1 point.

> **Why exclude these phases?** During ATO/ATC, "depth" and "spread" do not reflect immediately matchable liquidity. Including them would corrupt every book statistic. The lunch break is also not "missing data".

**T+2 settlement:** shares bought today are sellable only from the afternoon of T+2. Pre-trade lets you sell only what has *settled*.

**Tax and fees:** a 0.1% sell tax on sale value; the broker fee is configured in `configs/fees.yaml` (currently an illustrative 0.15%, to be replaced by the published schedule before real use).

**Foreign room:** the remaining foreign-ownership allowance. When room is nearly exhausted, foreigners are blocked from buying; an accumulation signal then means less (flag `ROOM_TIGHT` at ≥ 95% used).

---

## 3. From raw messages to bars

### 3.1 The problem with streamed data

NEO publishes messages *on change*, not at regular intervals. An illiquid symbol can be silent 20 to 40 seconds while the feed is healthy. So every rolling statistic runs on **bars** (fixed time windows), never on raw messages.

### 3.2 Bars

- A fixed **15-second** and **1-minute** grid aligned to the local clock, only in continuous phases. Bar `b` covers `(start_b, end_b]`.
- Each bar holds: last trade price (`last`), mid of the last book (`mid`), volume and value (`vol`, `val`), foreign buy/sell flow, and **time-weighted** book statistics (spread in ticks, bid/ask depth in VND, OBI).
- A bar with no trades carries the old price and is flagged `no_trade`. For foreign flow, "no trade" is a **real observation** of value 0 (it enters the baseline).

### 3.3 Cumulative counters and why they must be "made monotone"

NEO reports *running totals* for the day (total volume, foreign buy volume, …). To learn "how much traded in this minute" you difference two readings. But sometimes a stale copy of the data slips in, dipping the number and then recovering it. Raw differencing then yields **spurious negative** and then **spurious positive** flow.

Solution: use the series `C(t) = highest value seen up to t`. A value below `C` is treated as a stale copy: it creates no flow, and its recovery is not counted again. Only when a counter stays below `C` **long enough** (≥ 20 consecutive frames **and** ≥ 60 seconds) is it treated as a real reset.

*Example (assumed):* readings of foreign buy volume: 1,000 → 1,200 → **900** (stale copy) → 1,300. Raw differences: +200, **−300**, **+400** (sum +300). Monotone series: 1,000 → 1,200 → 1,200 → 1,300, i.e. +200, 0, +100 (sum +300). The totals agree, but there is no false negative in the middle.

### 3.4 Foreign value: why we compute it ourselves

NEO's foreign buy/sell *value* fields oscillate and are not monotone. The system does not use them and instead computes:

```text
ΔNFV (VND) = (Δ foreign buy vol − Δ foreign sell vol) × bar VWAP
bar VWAP   = Δ total traded value / Δ total traded volume
```

---

## 4. The statistical toolkit

Three tools are used again and again.

### 4.1 Robust z-score: "how far from normal?"

The ordinary z-score uses the mean and standard deviation. But a few spiky minutes drag both off and the yardstick breaks. **Robust z** uses the *median* and the *MAD* (median absolute deviation), which outliers do not pull:

```text
rz(x) = (x − median(S)) / scale
scale = max( 1.4826 × MAD(S),  IQR(S)/1.349,  floor )
```

- `1.4826` and `1.349` make the scale equivalent to a standard deviation when data is normally distributed.
- **Scale floor** (module A: 50 million VND): in a quiet minute MAD is near 0 and z would blow up. The floor prevents that.
- If MAD and IQR are both 0: the result is "none" + flag `DEGENERATE_BASELINE`. We never divide by ε.
- At least **30 points** of baseline are needed, otherwise "none" + `INSUFFICIENT_BASELINE`.

*Example (assumed):* a baseline has median 10 million, MAD 20 million, IQR/1.349 ≈ 22 million. `1.4826 × 20 = 29.7 million` and `22 million` are both below the 50 million floor, so the scale is **50 million**. The minute under test has ΔNFV = 150 million: `z = (150 − 10) / 50 = 2.8`. That does not pass the 3.5 spike threshold, matching intuition: 150 million in a quiet minute is not a big deal.

### 4.2 CUSUM: "is the deviation persistent?"

One spiky minute is not enough to conclude. **CUSUM** accumulates same-direction deviations, subtracting an allowance `k` each step so that noise does not pile up; it signals only when the total passes threshold `h`:

```text
z̃ = clip(z, ±5)                    ← clip so one extreme minute cannot dominate
S⁺ new = max(0, S⁺ old + z̃ − k)    ← accumulation on the buy side
S⁻ new = max(0, S⁻ old − z̃ − k)    ← accumulation on the sell side
k = 0.5 ;  h = 4.0
```

CUSUM resets to 0 at the start of a session and carries over the lunch break. The two sides run **independently**: a brief opposite beat does not erase a running streak.

*Example (assumed):* z̃ values 1.2, 2.5, 3.1, 2.8, 1.9.

| Bar | z̃ | S⁺ = max(0, previous S⁺ + z̃ − 0.5) | Above h = 4? |
|---|---|---|---|
| 1 | 1.2 | 0.7 | no |
| 2 | 2.5 | 2.7 | no |
| 3 | 3.1 | 5.3 | **yes** |
| 4 | 2.8 | 7.6 | yes |
| 5 | 1.9 | 9.0 | yes |

The largest single z̃ is only 3.1 (short of the 3.5 for a spike), yet CUSUM captures the **persistence** of the buying. With the "hold ≥ 3 consecutive bars" rule (section 5.5) the alert is emitted at bar 5.

### 4.3 Time-of-day baseline: "compared with exactly this time"

Intraday volume is U-shaped: busy at open and close, quiet in between. A 200 million foreign flow at 09:20 is ordinary but at 10:45 it is large. So bar `s` of today is compared with the bars at position `s ± 2` over the **previous 10 sessions** (at least 5).

When fewer than 5 prior sessions exist, a pooled "all time-slots" baseline is used and a warm-up flag is set (`WARMUP_BASELINE`).

> **Module A's current state:** the engine does not yet pass prior-session samples to module A, so the baseline is always an expanding window *within the same session* and every module A alert carries `WARMUP_SAME_SESSION` (severity capped at INFO). This is the next piece of work; see [`LIMITATIONS.en.md`](LIMITATIONS.en.md).

### 4.4 Empirical percentile

`pct(x) = (number of baseline points < x + 0.5 × number equal to x) / total points`. It tells you which "percentile" of history x falls in.

---

## 5. Module A: foreign flow

**Question:** is foreign money quietly accumulating (or distributing)?

### 5.1 Steps

| Step | Computes | Formula (abridged) |
|---|---|---|
| 1 | Net foreign flow per bar | `ΔNFV = (Δbuy vol − Δsell vol) × VWAP` |
| 2 | Foreign share of turnover | `FShare = (ΔFB + ΔFS) / bar traded value` |
| 3 | Unusualness | `zA = robust z of ΔNFV against the same-time-of-day baseline` |
| 4 | Persistence | CUSUM `S⁺`, `S⁻` on `zA` clipped to ±5 |
| 5 | Has the price reacted | `R_run = ln(current mid / mid before the run began)`, versus `σ_run = σ_1m × √bars` |
| 6 | Context | room used `RU = 1 − room left / total room`; futures foreign flow (explanation only, never a trigger) |

### 5.2 Classification

A directional label requires one side to **dominate**:

- `S⁺ > h` and `S⁺ ≥ S⁻` → consider **accumulation** (ACCUM).
- `S⁻ > h` and `S⁻ > S⁺` → consider **distribution** (DIST).
- Otherwise → **MIXED** ("two-way signal"), no directional alert.

For the accumulation side, look at price (for distribution flip the sign of `R_run`; `c = 1.0`):

| Condition | Label | Meaning |
|---|---|---|
| `\|R_run\| ≤ c·σ_run` **and** `pct(FShare) ≥ 0.6` | **STEALTH_ACCUMULATION** | Foreigners buy steadily with a high share of turnover while price barely moves → **quiet accumulation** |
| `R_run > c·σ_run` | **AGGRESSIVE_ACCUMULATION** | Price already ran with the flow → aggressive, no longer "quiet" |
| otherwise | **ACCUMULATION** | Accumulating but not meeting either condition (for example a low foreign share) |
| `R_run < −c·σ_run` | adds flag **ABSORPTION** | Foreigners accumulate but price falls: someone else is selling harder |

The distribution side mirrors this (STEALTH_DISTRIBUTION, AGGRESSIVE_DISTRIBUTION, …).

There is also **FLOW_SPIKE** (informational): `|zA| ≥ 3.5` with no directional label yet.

*Example (assumed):* a CUSUM run has lasted 10 bars, `σ_1m = 5 bps`, so `σ_run = 5 × √10 ≈ 15.8 bps`. The mid price rose 6 bps over 10 minutes: `6 ≤ 15.8` (price has not reacted meaningfully). If the `FShare` percentile is ≥ 0.6 the label is **STEALTH_ACCUMULATION**. If price had risen 25 bps it would be **AGGRESSIVE_ACCUMULATION**.

### 5.3 Estimating σ (per-minute price volatility)

`σ_1m` comes from the median absolute deviation (times 1.4826) of 1-minute log mid returns in the baseline. When prior-session data is thin, `σ_1m = σ_daily / √225` from SSI history (60 sessions, adjusted prices) is used with flag `SIGMA_FROM_DAILY`. With no daily history either, flag `NO_SIGMA` applies and **no classification** is made (σ is never set to 0).

### 5.4 Severity

- Engine: INFO (a spike, or any alert during warm-up), WARN (a classification), HIGH (a classification **and** `|zA_day| ≥ 2` in the same direction).
- UI display uses a **multiple of the threshold**: `m = |signal| / threshold` where the threshold is `h` for classifications; `m ≥ 1` → info, `m ≥ 3` → warning, `m ≥ 10` → alert. (This does not change the severity stored in the database.)

### 5.5 Keeping alerts stable

- **Hysteresis:** a direction must hold ≥ 3 consecutive 1-minute bars before an alert is emitted; a direction flip must also hold ≥ 3 bars before the old alert ends.
- **10-minute cooldown** per direction; re-entering within it reopens the same alert.
- A same-direction sub-class change (for example from STEALTH to generic) does not open a new alert; escalation to AGGRESSIVE is allowed and links `parent_alert_id`.

### 5.6 Whole-day figures

- Finished session: `NFV_day = foreign buy value − foreign sell value` from SSI history.
- Running session: the sum of bar `ΔNFV` plus the initial "seed" part, flagged `PROVISIONAL` until SSI settles.
- `zA_day` is compared with 60 finished sessions.

### 5.7 Ranking

Each minute, symbols are ranked: STEALTH first, then AGGRESSIVE, then generic, then MIXED/none; within a tier by CUSUM descending, then `|zA|`, then symbol. A warming-up symbol ranks after peers of the same tier.

---

## 6. Module B: book integrity

**Question:** is the thickness of the book real liquidity?

### 6.1 Basic measures (each snapshot)

| Measure | Formula | How to read it |
|---|---|---|
| Spread in ticks | `(ask1 − bid1) / tick` | Must be an integer ≥ 1 in continuous trading |
| Spread bps | `(ask1 − bid1) / mid × 10⁴` | The cost of "crossing the bid-ask gap" |
| Depth | `Σ qty` and `Σ price × qty` over 3 levels | How much is available to trade |
| OBI | `(Dbid − Dask) / (Dbid + Dask)` ∈ [−1, 1] | > 0: the buy side is thicker |
| WOBI | OBI weighted `1/k` by level | Emphasises levels near the price |
| OFI | Cont–Kukanov–Stoikov, over 3 levels | Net order-flow pressure |

### 6.2 Trade or cancel? The virtual book

When depth at a level drops there are two possibilities: it was **traded** (real) or **cancelled** (possibly phantom). To tell them apart you need to know how much traded at that level.

The difficulty: NEO sends trade information (cumulative volume, last price) and book information in **different messages**; trades often arrive 1 to 3 messages before the book reflects them. If you see the book shrink before you see the trade, you wrongly call it a "cancel".

The solution is a per-symbol **virtual book**: start from the latest observed book; each time new traded volume arrives, "walk" outward from the best price, subtracting volume level by level. When the real book updates, what remains of the drop **after deducting trades** is the cancellation:

```text
Rem(p)     = max(0, q_before(p) − q_after(p))     ← how much dropped at level p
Cancel(p)  = max(0, Rem(p) − Traded(p))           ← the remainder after deducting trades
```

An interval that cannot be explained (implied VWAP off by more than one tick versus the actual VWAP) is flagged `AMBIGUOUS_EXEC` and **books no cancellations** for that interval.

### 6.3 A wall vanishes: REPRICE or PULL?

**Wall:** a price level whose size is ≥ the 90th percentile of that symbol's level sizes, persisting long enough (≥ 1 second; ≥ 3 seconds at the best price), and not at the ceiling/floor.

When a wall drops sharply, three cases are told apart:

| What happened | Label | Meaning |
|---|---|---|
| ≥ 50% of the withdrawn size *moved* to a more aggressive same-side price and is still there on the next message | **REPRICE** | The same participant just changed price; liquidity did not disappear |
| ≥ 80% cancelled, price approaching (or the wall was at the best price), no recovery after 1 second | **PULL** | "Phantom" liquidity withdrawn when needed |
| The size comes straight back (book flicker) | discarded | Noise from the data replica |

Two important noise filters: an **echo guard for trades** (if trading at that level before the moment under test already reached ≥ 50% of the wall, no event is emitted) and **confirmation on the next message**.

*Example (real data, VIC 2026-11-16 13:04):* the wall at ask 248,300 held 6,900 shares (≈ 1.713 bn VND). About 34.5 seconds later the wall vanished; after deducting trades, the net cancel was 6,700 shares (97% of the wall, above the 80% threshold), about 1.664 bn VND. This is a **PULL** on the ask side.

### 6.4 SWEEP and resilience

**Sweep:** an order consumes the whole best queue and the best price moves. The system measures `τ`: how long until the spread and the best queue recover to ≥ 80% of their earlier level. `τ` is censored at 120 seconds (or the end of the continuous phase). A large `τ` means the book recovers poorly.

### 6.5 Composite flags

- **THIN_BOOK:** total depth (VND) at or below its own 10th percentile **and** spread ≥ 2 ticks.
- **LIQUIDITY_TRAP ("phantom-liquidity indication")**, equities only, evaluated each minute on one side: in the last 5 minutes there are **≥ 2 PULLs** on the same side **and** an abnormal cancel ratio (`zCR ≥ 3`). Severity WARN; HIGH if the opposite side is also thin or recovery is abnormally slow.

`Cancel ratio CR = Σ cancel / Σ depth` within the bar; `zCR` is its robust z against the same-time-of-day baseline.

> This is a **descriptive indication**, not proof of manipulation. The data has only 3 levels and shows no individual orders.

---

## 7. Module C: impact and the limit gate

**Question:** if I buy or sell X VND now, what will it cost, how long will it take, and does it breach any limit?

### 7.1 Inputs and reference data

Symbol, side (buy +1 / sell −1), notional `N` or quantity, `as_of` (default: the latest data), maximum participation `ρ` (default 10%), optional limit price.

The book used is **the latest "accepted" snapshot with time ≤ as_of**. Average liquidity `ADV20_vnd` is the mean traded value over the last 20 sessions (by *value*, so a corporate action that changes the share count does not distort it); `σ_daily` is the robust standard deviation of daily log returns (adjusted prices, 60 sessions).

### 7.2 Step 1. Quantity

`Q = round down to a 100-share lot of (N / reference price)`, with the reference price the best ask when buying and the best bid when selling.

### 7.3 Step 2. Walk the visible book

Fill the 3 levels in turn (stopping at the limit price or ceiling): `Q_vis = Σ x_k`, `VWAP_vis = Σ x_k·p_k / Q_vis`.

*Example (real data, VIC 2026-11-16 13:04:03.386, buy 10 bn):*

| Level | Ask price | Quantity |
|---|---|---|
| 1 | 248,100 | 200 |
| 2 | 248,200 | 400 |
| 3 | 248,300 | 6,900 |

- `Q = floor(10,000,000,000 / (248,100 × 100)) × 100 = 40,300` shares.
- Walking 3 levels: `Q_vis = 200 + 400 + 6,900 = 7,500` shares, only **18.6%** of Q.
- `VWAP_vis = (200×248,100 + 400×248,200 + 6,900×248,300) / 7,500 = 248,289.33`.
- Over 80% of the order **cannot fill immediately** in the displayed book. And those very 6,900 shares at level 3 are withdrawn about 34.5 seconds later (the PULL in section 6.3); pre-trade at 13:04:38 flags `VISIBLE_DEPTH_UNRELIABLE`.

### 7.4 Step 3. Impact cost: the square-root law

```text
I_bps(Q; κ) = 0.5 × spread_bps  +  κ × σ_daily × √(Q / ADV20) × 10⁴
```

- **0.5 × spread:** the cost of crossing the bid-ask gap (paying half the spread).
- **Square-root term:** price impact. An order 4× larger does not cost 4× as much; the *impact part* only doubles (because of the square root). Empirical work across many markets supports this form (Almgren et al. 2005; Tóth et al. 2011).
- **κ ∈ {0.5, 1.0}:** a coefficient from the range reported in the literature, *not calibrated* on the system's own executions, so the result is always a **range** `[I_lo, I_hi]`.
- Cost in VND = `I_bps / 10⁴ × Q × mid`.
- `I_bps` is **independent of ρ**: participation affects only the *schedule* (step 5).

*Example (assumed):* Q = 40,300, price ~248,000, spread 4 bps, `σ_daily = 2%`, `ADV20 = 400,000` shares. `Q/ADV20 = 0.10075`, `√ = 0.3174`.

| κ | Calculation | Impact | Cost |
|---|---|---|---|
| 0.5 | `2 + 0.5 × 0.02 × 0.3174 × 10⁴` | **33.7 bps** | ≈ 33.7 million VND |
| 1.0 | `2 + 1.0 × 0.02 × 0.3174 × 10⁴` | **65.5 bps** | ≈ 65.4 million VND |

(The project's test fixtures record the real forecast range for the VIC 10 bn example as `[16.18, 30.34]` bps, using that symbol's actual data.)

### 7.5 Step 4. Ceiling/floor check

Expected average price `P̂ = mid × (1 + side × I_hi/10⁴)`. If buying and `P̂` exceeds the ceiling (or selling and it falls below the floor), flag `BAND_BREACH_LIKELY` and report the fraction fillable inside the band.

### 7.6 Step 5. Execution schedule

With expected volume per minute `EV(slot)` (the median of same-time-of-day bars over ≥ 5 prior sessions; if there are not enough, `ADV20/225` with flag `FLAT_PROFILE`):

```text
Capacity after m minutes = Σ ρ × EV(start slot + j),  j = 0 … m−1
Minutes needed = the smallest m such that capacity ≥ Q
```

If the session ends first: estimate days `≈ Q / (ρ × ADV20)` and flag `MULTI_DAY`.

*Example (assumed, continued):* `EV = 400,000/225 ≈ 1,778` shares/minute, `ρ = 10%` → 178 shares/minute. `40,300 / 177.8 ≈ 227` minutes ≈ 3.8 hours.

### 7.7 Step 6. The limit gate

Twelve checks; each returns PASS / WARN / REJECT with a **measured value**, a **threshold** and a **reason**. The overall result is the worst check.

| Check | Measures | WARN | REJECT |
|---|---|---|---|
| `ORDER_NOTIONAL_MAX` | Order value | ≥ 5 bn | ≥ 20 bn |
| `PARTICIPATION_ADV` | `Q × price / ADV20_vnd` | ≥ 5% | ≥ 10% |
| `POST_TRADE_WEIGHT` | A single name's weight after the order | ≥ 20% | ≥ 30% |
| `POST_TRADE_HHI` | HHI concentration index | ≥ 0.25 | ≥ 0.35 |
| `POST_TRADE_TOP3` | Sum of the 3 largest weights | ≥ 60% | ≥ 75% |
| `LIQUIDITY_DAYS` | Post-trade position / (ρ × ADV20) | ≥ 1 day | ≥ 3 days |
| `BAND` | Expected average price vs ceiling/floor | | |
| `LOT` | Quantity is a multiple of 100 | | |
| `CASH` (buy) | Cash ≥ `Q × P̂ × (1 + fee)` | | |
| `SELLABLE` (sell) | Enough T+2-settled shares to sell | | |
| `RESTRICTED` | Symbol is on the restricted list | | |
| `DATA_QUALITY` | Data is trustworthy enough | `INDICATIVE_ONLY`, `STALE_BOOK_ASOF`, `VISIBLE_DEPTH_UNRELIABLE` | `DATA_MISSING` |

Threshold values live in `configs/limits.yaml`. In simulation there is also `SELF_CROSS`: reject if a working opposite-side order for the same symbol exists.

**Computing post-trade weights:** every holding is valued at *its own* price at `as_of` (not at the order symbol's price). Post-trade quantity = settled + unsettled + working buy remainder + `Q` (buy) or minus `Q` (sell). `NAV = cash after + Σ quantity × price`.

*Example (assumed):* a portfolio of 3 names with post-trade weights 50%, 30%, 20%. `HHI = 0.5² + 0.3² + 0.2² = 0.25 + 0.09 + 0.04 = 0.38 ≥ 0.35` → `POST_TRADE_HHI` = **REJECT**. A single-name weight of 50% ≥ 30% also REJECTs; Top 3 = 100% ≥ 75% also REJECTs.

**Missing portfolio:** portfolio-dependent checks REJECT (`PORTFOLIO_MISSING`); impact and the schedule are still computed.

### 7.8 Book-integrity context

If there was a PULL on the side about to be consumed in the 5 minutes before `as_of`: flag `VISIBLE_DEPTH_UNRELIABLE` with the quantity and value pulled; also report whether LIQUIDITY_TRAP is active, THIN_BOOK, and the median `τ` for that side. These are **flags only**; they do not automatically cut the expected liquidity.

### 7.9 Data freshness

`STALE_BOOK_ASOF` if: `as_of` falls in a disconnect interval, or *no symbol* had a message in the 10 seconds before `as_of` (the whole feed is silent), or the symbol is silent for over 30 minutes during continuous trading. A symbol silent 20 to 40 seconds while the feed is healthy is **not** treated as stale. `INDICATIVE_ONLY` if it is ATO/ATC.

### 7.10 Output

`{Q, Q_vis, pct_vis, VWAP_vis, cost_vis_bps, impact_bps:[lo,hi], cost_vnd:[lo,hi], minutes|days, flags[], checks[], inputs_echo, data_as_of, source:"NEO"}`. Input errors (`INVALID_INPUT`, `UNSUPPORTED_SYMBOL`) return immediately, without the gate.

---

## 8. Simulated execution and TCA

### 8.1 Simulated fills

Once an order passes the gate (PASS or WARN), it is "run" on data **after** the entry time (replay):

- **Taker only**, continuous phases only, paused over lunch.
- **Participation cap:** each interval, at most `ρ × market volume` traded in that interval, accumulated as "credit" and rounded to the 100 lot. Credit never exceeds the total `ρ × volume` that has elapsed (no look-ahead).
- **Liquidity:** walk the opposite side of the virtual book within the price limit and band.
- **Phantom guard:** at a price level you may fill only the part *still present* later, or the part the *market actually traded* at that level. The refused part is `PHANTOM_REFUSED`, split into `refused_at_pull` (matching a module B PULL event) and `refused_cancel` (vanished with no trade, not part of any PULL).
- Ends when filled or when continuous data runs out (`PARTIAL_EOD`).

### 8.2 Reserves and settlement

- Buy: reserve `R = Q × P̂_hi × (1 + fee)` up front; each fill deducts `value + fee` from cash and shrinks the reserve proportionally. Bought shares are *unsettled* until T+2 (on the trading calendar).
- Sell: reserve settled shares up front; each fill adds `value − fee − tax`.
- Available cash = cash − all open buy reserves; sellable = settled − all open sell reserves.

### 8.3 Fees and tax

`fee = rate × notional`; sell tax 0.1% of sale value.

### 8.4 TCA: measuring execution cost

With `P_dec` = mid at decision, `P_arr` = mid at arrival, `P_exec` = VWAP of fills, `s` = side (+1/−1):

| Component | Formula | Meaning |
|---|---|---|
| **IS** (implementation shortfall) | `s × (P_exec − P_dec) / P_dec × 10⁴` bps | Total cost against the decision moment |
| Delay | `s × (P_arr − P_dec) / P_dec × 10⁴` | Price drift while waiting |
| Arrival slippage | `s × (P_exec − P_arr) / P_arr × 10⁴` | The cost of filling |
| Fee | `fee / notional × 10⁴` | |
| Opportunity | `s × (P_end − P_dec) / P_dec × Q_unfilled/Q × 10⁴` | Missed gain on the unfilled part (Perold 1988) |

*Example (assumed):* buy, `P_dec = 100,000`, `P_exec = 100,150` → `IS = +15 bps` (it cost 15 bps).

### 8.5 Forecast vs realised

`error = IS_realised − midpoint(I_lo, I_hi)`; report MAE, bias, and **coverage** `P(I_lo ≤ IS ≤ I_hi)`. Order notionals are sampled log-uniformly between 0.5 and 20 bn at random continuous-trading times with a fixed seed; cells with n < 20 are marked insufficient; with fewer than 5 sessions the whole table is marked `PRELIMINARY`.

> ⚠ **Known bias:** replay is *open-loop*: a simulated order does not move later prices. Realised IS therefore **lacks permanent impact** and is biased **low** relative to the square-root forecast (which includes it). The only feedback modelled is the virtual book being depleted. Every accuracy table must carry this caveat.

---

## 9. Portfolio risk

A simulated portfolio (not a real account), configured in `configs/portfolio_demo.yaml`.

| Measure | Formula | How to read it |
|---|---|---|
| NAV | `cash + Σ q·P` | Net asset value of the portfolio |
| Weight | `w = q·P / NAV` | How much each name takes |
| HHI | `Σ w²` | Concentration; 1/number of names if equal, 1 if all in one |
| Top-K | sum of the K largest weights | |
| Days to liquidate | `LD = \|q\|·P / (ρ · ADV20_vnd)` | Trading days (at ρ) needed to exit the position |

**Market stress.** Each name's `β` = the OLS slope of its daily log returns on VN30 returns (target 120 sessions from SSI). Under 60 observation pairs: `β = 1` with flag `BETA_DEFAULT`; 60 to 119: estimated with `BETA_SHORT`. A market shock of −5%, −10%, −15% gives `ΔNAV = Σ q·P·β·shock`.

**Liquidity stress.** Spread ×2: extra exit cost `Σ |q|·P·spread_bps/2/10⁴`.

*Example (assumed):* holding 1 bn VND of one name with β = 1.2; market −10% → `ΔNAV ≈ 1 bn × 1.2 × (−10%) = −120 million`.

---

## 10. Futures basis

Basis shows whether the VN30F1M future is rich or cheap against the VN30 index (reflecting cost of carry, expectations and arbitrage frictions).

- Aligned per bar; if one leg is older than 30 seconds the result is "none" + `STALE_LEG`.
- `basis_pts = F − I`; `basis_bps = basis_pts / I × 10⁴`.
- `annualised carry = (basis_pts / I) × 365 / max(T, 1)`, `T` = days to expiry.
- Percentile of `basis_bps` against prior sessions at the same position in the contract's life (T ≤ 3, 4 to 10, > 10 days).
- `BASIS_EXTREME` alert: percentile ≥ 0.975 or ≤ 0.025 for ≥ 3 consecutive bars **and** contract volume ≥ that slot's median; 15-minute cooldown.

*Example (assumed):* `F = 1,250.0`, `I = 1,245.0`, `T = 10` days. `basis = 5.0` points = 40.2 bps; `carry = (5/1245) × 365/10 ≈ 14.7% per year`.

---

## 11. NEO vs SSI reconciliation

For each symbol and session, compare close, total volume, total value, foreign buy/sell value: `deviation = |NEO − SSI| / max(|SSI|, ε)`. Tolerances: price 0 ticks, volume 0.5%, value 0.5%, foreign 2%; per minute: cumulative volume 1% (timestamp alignment ± 1 bar). **NEO always stays primary**; SSI is only a cross-check. It currently runs through `scripts/recon_neo_ssi.py`.

---

## 12. Where the thresholds come from

Every threshold lives in `configs/analytics.yaml` and `configs/limits.yaml`; the validation report runs a sensitivity analysis over a grid of thresholds.

| Threshold | Value | Basis |
|---|---|---|
| Robust z spike | 3.5 | Iglewicz & Hoaglin modified-z convention |
| CUSUM `k`, `h` | 0.5, 4 | Standard ARL design for detecting a 1σ shift |
| z clip for CUSUM | ±5 | Robust CUSUM (Hawkins & Olwell 1998) |
| ΔNFV scale floor | 50 million VND | Quiet-minute foreign-flow noise floor |
| "Quiet" `c` | 1.0 × σ_run | Price move within one normal standard deviation |
| Minimum foreign share for STEALTH | percentile 0.6 | Foreigners must take a meaningful share |
| Large wall | ≥ 90th percentile | Rule of thumb; sensitivity analysis reported |
| PULL | ≥ 80% cancelled, 1 s confirmation | Rule of thumb; sensitivity analysis reported |
| LIQUIDITY_TRAP | ≥ 2 PULLs / 5 min, `zCR ≥ 3` | Rule of thumb |
| Participation ρ | 10% | A common institutional participation cap |
| κ | 0.5 to 1.0 | Empirical square-root-law range in the literature |
| Baseline | 10 sessions, minimum 5, ± 2 minute window | Balance of freshness and sample size |

---

## 13. How to read a signal correctly

1. **Always read the quality flags before the number.** `WARMUP_SAME_SESSION`, `STALE_BOOK_ASOF`, `FLAT_PROFILE`, `PROVISIONAL`, `DEGENERATE_BASELINE` all say "this number is less certain".
2. **An alert is an indication, not a conclusion.** STEALTH_ACCUMULATION does not say "price will rise"; it says "foreigners are buying steadily and price has not reacted yet".
3. **Read the number with its threshold.** Each alert states the value, the threshold and the multiple of the threshold.
4. **Pre-trade gives a range, not a point.** Use `I_hi` to plan for the bad case.
5. **Remember the data limits.** A 3-level book shows no individual orders; there are few sessions so every statistic is small-sample.
6. **TCA is biased low** because replay is open-loop.

---

## 14. Glossary

| Term | Meaning |
|---|---|
| **ADV20** | 20-session average liquidity (average daily traded value) |
| **ATO / ATC** | Periodic auctions that set the opening / closing price |
| **Bar** | A fixed time window (15 s, 1 min) that aggregates data |
| **Basis** | The gap between a futures price and the index |
| **bps** | Basis points; 1 bp = 0.01% |
| **CUSUM** | Cumulative sum to detect persistent shifts |
| **HHI** | Herfindahl–Hirschman concentration index, `Σ w²` |
| **IS** | Implementation shortfall: execution price against the decision-time price |
| **κ** | Coefficient of the square-root impact model |
| **MAD** | Median absolute deviation |
| **NAV** | Net asset value of the portfolio |
| **NFV** | Net foreign value (buy minus sell) |
| **OBI / WOBI** | Order-book imbalance (unweighted / level-weighted) |
| **OFI** | Order-flow imbalance |
| **PULL** | Withdrawal of a large wall as price approaches |
| **REPRICE** | Moving a wall to a more aggressive price |
| **ρ** | Maximum participation rate in market volume |
| **Foreign room** | Remaining foreign-ownership allowance |
| **Robust z** | A z-score using the median and MAD |
| **Sweep** | An order consuming the entire best-price queue |
| **Tick** | The smallest price increment |
| **TCA** | Transaction-cost analysis |
| **VWAP** | Volume-weighted average price |

---

## 15. References

- Almgren, R., Thum, C., Hauptmann, E., Li, H. (2005). *Direct estimation of equity market impact.* Risk.
- Cont, R., Kukanov, A., Stoikov, S. (2014). *The price impact of order book events.* Journal of Financial Econometrics.
- Foucault, T., Kadan, O., Kandel, E. (2005). *Limit order book as a market for liquidity.* Review of Financial Studies.
- Froot, K., O'Connell, P., Seasholes, M. (2001). *The portfolio flows of international investors.* Journal of Financial Economics.
- Hawkins, D., Olwell, D. (1998). *Cumulative Sum Charts and Charting for Quality Improvement.* Springer.
- Iglewicz, B., Hoaglin, D. (1993). *How to Detect and Handle Outliers.* ASQC.
- Large, J. (2007). *Measuring the resiliency of an electronic limit order book.* Journal of Financial Markets.
- Lee, C., Ready, M. (1991). *Inferring trade direction from intraday data.* Journal of Finance.
- Page, E. S. (1954). *Continuous inspection schemes.* Biometrika.
- Perold, A. (1988). *The implementation shortfall: paper versus reality.* Journal of Portfolio Management.
- Richards, A. (2005). *Big fish in small ponds: the trading behavior and price impact of foreign investors in Asian emerging equity markets.* Journal of Financial and Quantitative Analysis.
- Tóth, B., Lempérière, Y., Deremble, C., de Lataillade, J., Kockelkoren, J., Bouchaud, J.-P. (2011). *Anomalous price impact and the critical nature of liquidity in financial markets.* Physical Review X.
