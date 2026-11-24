# Undercurrent

## 1. Overview

**Read the undercurrent of Vietnam equities** — not only last price and printed volume on
a retail quote board.

> On one screen you see foreign money building quietly, liquidity walls vanishing, and
> the true cost of a large order before you click send.

Current demo corpus:

- **6 trading sessions** **2026-11-16 … 2026-11-23** (weekends excluded; **24 Nov**
  is a market holiday — no session).
- **~1.2–1.9M frames/day** on cash equities (session **18 Nov**: ingest =
  **1,541,234** frames).
- **32 cash symbols** plus **VN30F** (futures get book metrics, not §B11 traps).

Analytics, alerts, risk, and execution numbers are **NEO-primary**; SSI supplies daily
bars and reconciliation only — never silent intraday backfill.

## 2. The problem

A quote board shows **price, volume, and three book levels** — fine for small tickets,
not for structural and execution risk.

> Three blind spots on every desk: foreign flow **buried in aggregates**, bid/ask **walls
> that disappear** before you trade, and **slippage** on size versus your decision price.

1. **Foreign flow** — cumulative NN buy/sell hides multi-bar **stealth** runs below a
   single “block” headline.
2. **Phantom liquidity** — large L1–L3 size that **pulls** (PULL) or **reprices** (REPRICE)
   within seconds; the board still looks deep until you go taker.
3. **Real execution cost** — multi‑billion notional needs **impact**, a **participation**
   schedule ρ, and limit checks — none of that lives on a price board.

Undercurrent maps those gaps to modules A, B, and C, plus **simulation & TCA** to
compare forecast vs replayed outcome.

## 3. Three questions → three modules (+ Simulation & TCA)

**A — Foreign Flow Radar** — Is foreign money **quietly** accumulating or distributing?
Per-bar $\Delta NFV$, robust $z_A$, and two-sided CUSUM.

**B — Book Integrity** — Is the visible L3 book a **liquidity trap** (big wall then yank)?
Virtual book, **PULL** / **REPRICE** events, thin book, trap signals.

**C — Pre-trade Impact & Limit Gate** — Trade **$N$ VND now**: cost (bps), schedule with
default ρ, and do simulated portfolio limits **pass**?

**Simulation & TCA** — Orders are **simulated only** (`is_simulated`); no NEO order
endpoints. Compare realized **implementation shortfall (IS)** to the pre-trade impact band.

## 4. From tick to insight

```
 0  NEO WebSocket/REST  +  SSI FastConnect (T+1)
         |
 1  bronze — raw payloads, run_id, verification hashes
         |
 2  silver — tick/qty/phase normalization, DQ flags
         |
 3  engine — modules A / B / C on the event clock
         |
 4  exec — simulated fills + TCA (open-loop replay)
         |
 5  API /v1 — quality envelope + config_hash
         |
 6  console — Foreign Radar, Book Terrain, Pre-trade, TCA report
```

**0 — Sources:** NEO is intraday truth; SSI is `ref.daily_bar` (ADV20, $\sigma_d$) and
reference — no silent substitute when NEO is missing.

**1 — Bronze:** Store raw feed for **reproducible replay**; same bronze + config → same
metric hashes (see `docs/locks`).

**2 — Silver:** VND/shares units, `session_date` in Asia/Ho_Chi_Minh; DQ flags (`STALE_BOOK`,
`FEED_GAP`, …).

**3 — Engine:** No wall clock; metrics at $t$ use data $\le t$; baselines from **prior**
sessions only (`d' < d`).

**4 — Exec:** Fills on the accepted stream with ρ; refuse phantom liquidity
(`PHANTOM_REFUSED`); TCA reports IS, delay, fees.

**5 — API:** Every payload carries `OK` / `DEGRADED` / `NO_DATA` / `FAILED`, `run_id`,
`config_hash`.

**6 — Console:** Renders explanations — no client-side financial recomputation.

> **Guarantee:** event-time processing, no look-ahead, no live orders — read and simulate
> only.

## 5. Module A — Foreign Flow Radar

**Question:** Is foreign money **buying slowly and persistently** (STEALTH) rather than in
one aggressive burst?

**Intuition:** Each 1‑minute bar, $\Delta NFV$ comes from monotonic NN share deltas × bar
VWAP — not oscillating wire “value” fields. A long positive drift pushes CUSUM $S^+$ over
$h$.

**How it works (steps):**

1. Compute $\Delta NFV_b$ and robust $z_A$ vs prior-session baselines.
2. Winsorize and update CUSUM $S^+$, $S^-$ (session reset).
3. Classify STEALTH vs AGGRESSIVE; cooldown unless severity escalates.

**Real case — VPB, STEALTH_ACCUMULATION:** Session **2026-11-18**, **14:24** ICT —
$z_A \approx +112.09$, $\Delta NFV \approx +5.57$ billion VND, CUSUM run **$h = 4$**
bars. Stealth accumulation: $|R_{run}|$ stays small vs an aggressive window but $S^+$
crossed threshold.

**How to read Foreign Radar:** VPB rises in the STEALTH tier; $\Delta NFV$ chart stays
positive; badge `STEALTH_ACCUMULATION`; compare $z_A$ to baseline median/MAD bands.
Cooldown does not block STEALTH → AGGRESSIVE escalation.

**Limits:** Fewer than {{analytics.baseline.min_sessions}} clean sessions → pooled warmup;
`FEED_GAP`/`PARTIAL` bars skip CUSUM; z-only spike → `FLOW_SPIKE`.

<details>
<summary>Technical detail</summary>

FORMULAS §A1–§A6: $\Delta NFV_b = \Delta FB_b - \Delta FS_b$;

$$z_A = \frac{\Delta NFV - \mathrm{median}}{\mathrm{scale}},\quad
\mathrm{scale} = \max(1.4826\cdot\mathrm{MAD},\mathrm{IQR}/1.349,s_{\mathrm{floor}})$$

$s_{\mathrm{floor}} = {{analytics.foreign_flow.s_floor_vnd}}$ VND; spike when
$|z_A| \ge {{analytics.foreign_flow.spike_z}}$.

CUSUM (§A4): $k = {{analytics.foreign_flow.cusum.k}}$, $h =
{{analytics.foreign_flow.cusum.h}}$, clip $|z| \le
{{analytics.foreign_flow.cusum.z_clip}}$.

STEALTH: $|R_{run}| \le c\cdot\sigma_{run}$, $c = {{analytics.foreign_flow.stealth_c}}$;
foreign share $\ge {{analytics.foreign_flow.fshare_min_pct}}$ (pct). Cooldown
{{analytics.foreign_flow.cooldown_min}} min.

</details>

## 6. Module B — Book Integrity

**Question:** Is the price level you see a **real wall** or **phantom** depth about to
move?

**Intuition:** The engine maintains virtual book $V$: trades debit depth; unexplained
removals are cancels. A **wall** is large, persistent size; if gross drop is not explained
by aggressive **REPRICE** → **PULL**.

**How it works (steps):**

1. Allocate trades to opposite-side levels on $V$ (trades often lead the book 1–3 frames).
2. Arm a wall when size ≥ pct{{analytics.book.wall_size_pct}} with enough snapshots/age.
3. Within {{analytics.book.pull_max_seconds}} s: try REPRICE first, PULL on the residual.
4. Tag `at_touch` when the wall was at the best price; STALE_BOOK drops A→B→A flicker.

**PULL case — VHM:** **2026-11-23** **11:17:30**, ASK **60,600** — **net_cancel**
**201,900** shares on **wall_qty_t0** **228,200** (~88% gross drop, no qualifying
REPRICE). Book Terrain: PULL event in warn styling; `net_cancel` is depth yanked not
explained by trade or reprice.

**REPRICE case (not a trap) — FPT:** BID **44,150** at **10:12:53** — quantity reappears
at **44,200**, **moved_qty** **104,900** shares; small `cancelled_net` because most size
**moved aggressively**, not phantom pull.

**Console reading:** PULL = liquidity yank; REPRICE = aggressive reprice; `at_touch`
highlights best-price risk. Recent pull before pre-trade → `VISIBLE_DEPTH_UNRELIABLE`
(flag only, no automatic haircut).

**Limits:** **Three NEO levels** only; no iceberg; §B8.4 **MULTI_LEVEL_PULL** is
experimental (default off) — excluded from §B11 traps.

<details>
<summary>Technical detail</summary>

FORMULAS §B5–§B11: wall persistence {{analytics.book.wall_min_snapshots}} snapshots,
`pull_removed_frac` = {{analytics.book.pull_removed_frac}}, default `reprice_moved_frac`
0.50 (REPRICE and PULL are mutually exclusive on one wall).

STALE_BOOK §B8a: A→B→A within {{analytics.book.stale_book_max_sec}} s.

Trap `LIQUIDITY_TRAP`: $\ge$ {{analytics.book.trap_min_pulls}} pulls and $z_{CR} \ge
{{analytics.book.trap_cancel_z}}$ within {{analytics.book.trap_window_min}} min.

Resilience $\tau$: recover $\ge$ {{analytics.book.resilience_recovery_frac}} pre-sweep;
censored at {{analytics.book.resilience_censor_sec}} s.

</details>

## 7. Module C — Pre-trade Impact & Limit Gate

**Question:** For **$N$ VND** right now, what **impact** (bps), fill **schedule**, and
simulated **limit gate** outcome?

**Intuition:** Walk **L1–L3** for visible `cost_vis_bps`; square-root model on ADV20 and
$\sigma_d$ for the forecast band; gate against `configs/limits.yaml`.

**How it works (steps):**

1. `as_of` snapshot time; walk opposite side up to three levels.
2. Impact $I_{\mathrm{bps}}(Q;\kappa)$ with $\kappa \in [{{limits.impact_kappa}}]$.
3. Schedule slots with $\rho = {{limits.participation_rate}}$; EV volume from 1‑min baselines.
4. Checks: notional, participation vs ADV, weight, HHI, top‑3, liquidity days.

**TCA case — order 42 VIC 10B VND:** Realized **IS 14.01 bps** vs pre-trade `impact_bps`
forecast **[16.18 – 30.35]** bps (same bronze/config in lock). IS **below** the band
midpoint — typical **open-loop** bias: replay does not push prices after your simulated
order.

**Console:** Pre-trade band and limit flags; post-sim TCA table (IS, delay, arrival, fee)
against the §C impact range.

**Simulation mechanism (4 steps):**

1. Run **pretrade** (impact + limit gates) at `as_of`.
2. **Place** a simulated order — never sent to the market.
3. **Fill at $\rho$** on the virtual book during REPLAY (cycle) or LIVE.
4. **TCA** vs the forecast band (IS, fee, refused_*).

**Limits:** Only **observable** depth; pull within 5 min before `as_of` → unreliable
visible depth; ADV20/$\sigma_d$ are **T+1 SSI** — lagged.

<details>
<summary>Technical detail</summary>

FORMULAS §C2–§C6:

$$I_{\mathrm{bps}}(Q;\kappa) = 0.5\cdot\mathrm{spread\_bps} + \kappa \cdot \sigma_d
\cdot \sqrt{Q/\mathrm{ADV20}} \cdot 10^4$$

| Check | Threshold |
|-------|-----------|
| Order notional | {{limits.order_notional_max_vnd}} VND |
| Participation vs ADV20 | {{limits.participation_adv}} |
| Post-trade weight | {{limits.post_trade_weight}} |
| HHI | {{limits.post_trade_hhi}} |
| Top-3 | {{limits.post_trade_top3}} |
| Liquidity days | {{limits.liquidity_days}} |

Sim: `rho_portfolio` = {{limits.rho_portfolio}}; §S open-loop bias — realized IS tends
**low** vs permanent-impact forecast.

</details>

## 8. Trust

> **Reproducibility:** same bronze file + same `config_hash` → same `metrics_alerts_hash`,
> `tca_hash` — locked values in `docs/locks/hashes_lock.json` and notes in
> `docs/locks/baseline.md`.

- **Intraday DQ:** crossed/locked book, off-tick, `CUM_RESET`, frame dedup, `STALE_REGRESS`,
  `FEED_GAP`, EXCHANGE→receive latency.
- **API envelope:**
  - **OK** — feed sufficient for the requested metric.
  - **DEGRADED** — shown with flags (warmup, thin book, partial session, …).
  - **NO_DATA** — no bronze/snapshot for `as_of`.
  - **FAILED** — pipeline/DQ blocks trusting the numbers (no silent inference).

The console always shows `run_id`, `config_hash`, and quality — never hides degradation.

## 9. Honest limits

1. **NEO three-level book** — snapshots, not order-by-order; no iceberg or off-window depth.
2. **Intraday history** on demo from **2026-11-16**; long baselines need SSI daily bars.
3. **STALE_BOOK / echo / level-shift guards** — fewer false PULLs, not proof against spoofing.
4. **MULTI_LEVEL_PULL** — experimental, **off** by default; not fed into §B11 traps.
5. **Open-loop simulation** — biases realized IS **low** vs square-root forecast.
6. **SSI only daily** — ADV20, $\sigma_d$, finished-session NFV; not a NEO realtime substitute.

> We surface these limits in the UI and in lock docs — no promise of certain alpha.

## 10. Glossary & disclaimer

| Term | Short meaning |
|------|----------------|
| **PULL** | Wall liquidity yanked — gross drop not explained by REPRICE or trades |
| **REPRICE** | Aggressive same-side move — size shows at a better price |
| **wall** | Large persistent level (pct{{analytics.book.wall_size_pct}}) with age/snapshots |
| **at_touch** | Wall at L1 / best price at $t_0$ |
| **IS** | Implementation shortfall vs decision price (bps) |
| **ρ** | Participation rate vs expected volume |
| **ADV20** | Mean matched value over 20 sessions (SSI) |
| **$\sigma_d$** | Daily log-return scale (SSI, adjusted) |
| **bronze / silver** | Raw store / normalized layer before the engine |

**Academic analysis tool, not investment advice.** Outputs depend on NEO feed quality,
model assumptions, and thresholds at run time. No real market orders are placed.