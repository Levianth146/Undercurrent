# FORMULAS — Canonical specification

**🇬🇧 At a glance.** The canonical, exact specification of every metric, alert rule, impact model, TCA and risk calculation. It is deliberately written in English and is the **source of truth**: the code in `analytics/`, `execution/`, `risk/` matches it, and each function cites its section (for example `FORMULAS §B7`). Section map: §0 foundations (tick, phases, bars, robust statistics, baselines) · §A foreign flow · §B book integrity / liquidity trap · §C pre-trade impact and limit gate · §S simulation and TCA · §R portfolio risk · §Q NEO↔SSI reconciliation · §D futures basis. New to the topic? Start with the plain-language, worked-example version: [`FINANCE_LOGIC.en.md`](FINANCE_LOGIC.en.md). If code and this file disagree, fix one of them in the same change.

**🇻🇳 Tóm tắt.** Đặc tả chính xác, chuẩn mực của mọi chỉ số, quy tắc cảnh báo, mô hình tác động, TCA và tính toán rủi ro. Tài liệu cố ý viết bằng tiếng Anh và là **nguồn sự thật**: mã trong `analytics/`, `execution/`, `risk/` khớp với nó, và mỗi hàm trích dẫn mục của mình (ví dụ `FORMULAS §B7`). Bản đồ mục: §0 nền móng (bước giá, pha phiên, bar, thống kê robust, baseline) · §A dòng ngoại · §B toàn vẹn sổ lệnh / bẫy thanh khoản · §C tác động pre-trade và cổng hạn mức · §S mô phỏng và TCA · §R rủi ro danh mục · §Q đối soát NEO↔SSI · §D basis hợp đồng tương lai. Mới làm quen? Đọc trước bản giải thích bằng lời thường, có ví dụ tính tay: [`FINANCE_LOGIC.md`](FINANCE_LOGIC.md). Nếu mã và tệp này lệch nhau, phải sửa một trong hai trong cùng một thay đổi.


Single source of truth for every metric. Code in `analytics/`, `execution/`, `risk/` MUST match this file; each function docstring cites the section (e.g. `"""FORMULAS §B3"""`). If code and this file disagree, fix one of them in the same commit.

Conventions
- Prices in VND (integer đồng, stored NUMERIC(18,2)); quantities in shares; values in VND.
- `t` = snapshot event time (exchange_ts); `b` = bar index; `d` = session date (Asia/Ho_Chi_Minh).
- `ε = 1e-12` guards denominators; any metric whose denominator is 0 or input is missing returns `None` (never 0) and sets a quality flag.
- Point-in-time: a value at `t` uses only data with `exchange_ts ≤ t`. Baselines use **only prior sessions** (`d' < d`).
- Microstructure stats exclude phases ATO, ATC, PLO/put-through, lunch break (see §0.2).

---

## §0 Foundations

### §0.1 Tick size (equities, VND) — verify against current HOSE/HNX rules (docs/NEO_FIELDS.md)
- HOSE: P < 10,000 → 10; 10,000 ≤ P < 50,000 → 50; P ≥ 50,000 → 100.
- HNX, UPCoM: 100.
- Futures VN30F: 0.1 index point.
`spread_ticks = (ask1 − bid1) / tick(mid)`; must be an integer ≥ 1 in continuous trading, otherwise DQ `CROSSED_OR_LOCKED_BOOK` (≤0) or `OFF_TICK` (non-integer).

### §0.2 Session phases (HOSE equities, local time)
ATO 09:00–09:15 · CONT_AM 09:15–11:30 · BREAK 11:30–13:00 · CONT_PM 13:00–14:30 · ATC 14:30–14:45 · PT 14:45–15:00.
HNX: CONT_AM 09:00–11:30 · BREAK · CONT_PM 13:00–14:30 · ATC 14:30–14:45 · PLO 14:45–15:00.
Futures: ATO 08:45–09:00 · CONT 09:00–11:30, 13:00–14:30 · ATC 14:30–14:45.
Configured in `configs/market_rules.yaml`; prefer session status from NEO when available.

### §0.3 Price band
`ceil = round_down_to_tick(ref × (1 + band))`, `floor = round_up_to_tick(ref × (1 − band))`, band: HOSE 7%, HNX 10%, UPCoM 15%. Prefer ceil/floor fields from NEO; computed values used only for validation (DQ `BAND_MISMATCH`).

### §0.4 Bars
Bars on a fixed grid of length Δ ∈ {15 s, 60 s}, aligned to the local clock, only inside CONT phases. A bar `b` covers `(start_b, end_b]`.
- `last_b` = last trade price in bar (carry forward if none, flag `no_trade`).
- `mid_b` = mid of the last valid book in bar.
- `vol_b = cumvol(end_b) − cumvol(end_{b−1})`; `val_b` analogous, where `cumvol` is the
  monotone series of §0.4a. A real reset (§0.4a) ⇒ DQ `CUM_RESET`, bar flag `CUM_RESET`, bar
  vol / val / foreign flows = None.
- Book stats in bar: time-weighted mean of `spread_ticks`, `depth_bid_vnd`, `depth_ask_vnd`, `obi` (weights = seconds the snapshot was in force inside the bar).
- `slot(b)` = minutes since session open of CONT phase (AM slots 0–134, PM slots 135–224 for HOSE).

### §0.4a Cumulative counters (`bars-v2`)
Counters: `totalTradingVolume`, `totalTradingValue`, `foreignBuyVolume`, `foreignSellVolume`,
each per symbol and session, over the accepted frames (§B5: `STALE_REGRESS` already drops
frames whose total volume went backwards).
- **Monotone series:** `C(t)` = highest value seen up to `t` (running maximum, causal). A lower
  value is a stale replica frame: it adds no flow, and its recovery is not counted again.
- **Real reset** happens only at session start (state is per session date), or when a counter
  stays below `C` for **both** ≥ `counter_reset.min_low_frames` consecutive frames **and**
  ≥ `counter_reset.min_low_sec` seconds (defaults 20 and 60 s, `configs/dq.yaml`). At the
  confirming frame `C` restarts from the current value, with DQ `CUM_RESET`. A return to `C`
  clears the count. Evidence for the defaults (accepted frames, 2026-11-16 → 27, 9 sessions):
  only the two foreign volume counters dipped; every dip recovered; no dip had both ≥ 2
  frames and ≥ 0.11 s; the longest had 10 frames; single-frame dips lasted up to 18.9 s.
  The rule is pinned per bars logic version (`dq.yaml` is not part of `config_hash`).
- **Booking:** a bar's flow is the change of `C` since the last booked continuous-phase frame.
  Changes before the market's first continuous frame (ATO) are the seed and are not booked.
  Changes published during the lunch break are booked in the first afternoon bar that has a
  frame of that symbol. Changes after the last continuous frame (ATC, put-through, close)
  are not in any bar. A counter's first non-null value is a seed.
- Each counter is booked **on its own**: NEO leaves one foreign side NULL until it first
  trades, and that must not hold back the other side.
- Hence, per symbol and session, `Σ_b flow_b` = (last value in continuous trading) − (value
  when continuous trading opened, or the first value seen), for 15 s and 60 s bars alike.
  Foreign VND per increment = `Δshares × last price` of the frame that raised `C`.

### §0.5 Robust statistics (pure functions in `analytics/stats.py`)
- `median`, `MAD(x) = median(|x − median(x)|)`.
- **Robust z**: `rz(x | S) = (x − median(S)) / scale`, where
  `scale = max(1.4826·MAD(S), IQR(S)/1.349[, s_floor])` when MAD or IQR > 0.
  If MAD and IQR are both 0 → None + flag `DEGENERATE_BASELINE` (never divide by ε alone).
- Optional domain **scale floor** `s_floor` (Module A: `s_floor_vnd`, default 50e6 VND)
  enters the `max(...)` above so quiet baselines cannot inflate |z| unboundedly.
- Minimum baseline size `n_min = 30` points, else None + flag `INSUFFICIENT_BASELINE`.
- **Empirical percentile**: `pct(x | S) = (#{s < x} + 0.5·#{s = x}) / |S|`.
- **CUSUM** on standardized `z_b` (reset at session start): winsorize
  `z̃_b = clip(z_b, ±z_clip)` (default `z_clip = 5`; Hawkins & Olwell 1998 robust CUSUM),
  then `S⁺_b = max(0, S⁺_{b−1} + z̃_b − k)`, `S⁻_b = max(0, S⁻_{b−1} − z̃_b − k)`;
  defaults `k = 0.5`, `h = 4.0`. A run on a side starts when that side's S goes from
  0 to >0 and ends when it returns to 0. **Per-side runs** (`foreign-flow-v5`):
  `S⁺` and `S⁻` track independent run lengths / ΣΔNFV; a tick that starts the
  opposite side must not reset the labelled side's run.
- **EWMA** (display only): `μ_b = λx_b + (1−λ)μ_{b−1}`.

### §0.6 Time-of-day baseline
`Baseline(metric, symbol, slot s, d) = { metric(symbol, d', s') : d' in previous N sessions, |s' − s| ≤ w }`, defaults `N = 10` (min 5), `w = 2` slots (1-minute bars). Before 5 prior sessions exist, use pooled all-slot baseline and flag `WARMUP_BASELINE`.

---

## §A Foreign Flow Radar

Inputs per snapshot: cumulative intraday `FBV, FSV` (shares), `FBVal, FSVal` (VND), `room_remaining`, `room_total` (if available).

- §A1 Per-bar flows (NEO wire): bar foreign **value** increments use monotonic
  share deltas × interval VWAP — not Δ of NEO `foreignBuyValue` /
  `foreignSellValue` (those fields oscillate; see NEO_FIELDS §5.11):
  `ΔFBVol_b = foreignBuyVolume(end_b) − foreignBuyVolume(end_{b−1})` (shares),
  `ΔFSVol_b` analogous; interval VWAP =
  `Δ totalTradingValue / Δ totalTradingVolume` when Δvolume > 0;
  `ΔFB_b = ΔFBVol_b · VWAP_b`, `ΔFS_b = ΔFSVol_b · VWAP_b` (VND);
  `ΔNFV_b = ΔFB_b − ΔFS_b`. Increments come from the monotone series of §0.4a
  (`bars-v2`): a short dip is not a reset and never gives a negative increment. A real
  reset ⇒ DQ `CUM_RESET` and the affected bar increment is None.
- §A2 Foreign share of trading: `FShare_b = (ΔFB_b + ΔFS_b) / (val_b + ε)`; None if `val_b = 0`.
- §A3 Flow surprise: `zA_b = rz(ΔNFV_b | Baseline(ΔNFV, slot))` with
  `s_floor = s_floor_vnd` (config, default 50,000,000 VND; provenance: quiet-minute
  foreign-flow noise floor so MAD≈0 same-session warm-up cannot produce |z|≫10).
  MAD=IQR=0 → `DEGENERATE_BASELINE` (no ε denominator).
- §A4 Persistence: robust CUSUM on winsorized `z̃A_b = clip(zA_b, ±z_clip)`
  (`z_clip` config, default 5.0; Hawkins & Olwell 1998) → `S⁺, S⁻`.
  Accumulation when `S⁺ > h`; distribution when `S⁻ > h`.
  Run window (v5): for each side, bars and ΣΔNFV accumulate from the last bar
  that side was 0 until it returns to 0; sides are independent (see §0.5).
- §A5 Price response over the run `[b0, b]` (n bars): `R_run = ln(mid_b / mid_{b0−1})`,
  `σ_run = σ_1m(slot) · √n`, with `σ_1m` = robust scale `1.4826·MAD` of 1-minute log
  mid returns. If prior-session returns are insufficient: `σ_1m = σ_d/√225` from
  SSI `ref.daily_bar` adjusted closes (60 sessions), flag `SIGMA_FROM_DAILY`.
  If no daily history → flag `NO_SIGMA`; classification alerts suppressed (never σ=0).
- §A6 Classification at bar b (r19a10 lock — `foreign-flow-v5`):
  A directional class requires its side to **dominate**:
  - Dominant side: ACCUM if `S⁺ > h` AND `S⁺ ≥ S⁻`; DIST if `S⁻ > h` AND `S⁻ > S⁺`;
    else `MIXED` ("tín hiệu hai chiều") — **no directional alert**.
  - Sub-class of a dominant ACCUM side (`c = 1.0`; DIST mirrored with `S⁻`, `R_run` sign flipped):
    - `STEALTH_ACCUMULATION` if `|R_run| ≤ c·σ_run` AND `pct(FShare_b) ≥ 0.6`;
    - `AGGRESSIVE_ACCUMULATION` if `R_run > c·σ_run`;
    - `ACCUMULATION` (generic) otherwise (e.g. `|R_run| ≤ c·σ_run` with FShare < 0.6).
    - Flag `ABSORPTION` when `R_run < −c·σ_run` (price moves against the flow) —
      UI "Tích lũy · giá ngược chiều (hấp thụ)"; DIST mirrored
      "Phân phối · giá ngược chiều (đỡ giá)".
  - Every symbol with a dominant side has a class; ranking `class` == `classify()` at
    that bar (not open-alert-only — alerts may lag under §A10 hysteresis).
  - `FLOW_SPIKE` (info): `|zA_b| ≥ 3.5` without a dominant-side class.
  - Alert `value` = CUSUM of the labelled side (`S⁺` for ACCUM, `S⁻` for DIST).
  - **UI amount / window:** signed ΣΔNFV and minute count of the **labelled-side**
    CUSUM run (last bar that side was 0 → alert bar) — not the hysteresis hold
    start and not a restart of the opposite leg. Verb follows that sign, never the
    class label. Opposite session net stated explicitly.
  - **UI display severity** uses labelled-side CUSUM / `h` (not `max(S⁺, S⁻)`).
    Generic `ACCUMULATION`/`DISTRIBUTION` engine severity = INFO; STEALTH/AGGRESSIVE keep §A10.
- §A7 Room utilization: `RU = 1 − room_remaining / room_total` (None if total ≤ 0). Context flag `ROOM_TIGHT` if `RU ≥ 0.95` (buy-side constrained; accumulation signal less meaningful).
  **As of the bar** (`foreign-flow-v6`): for bar `b`, both room values are the latest ones from
  updates of the same session received strictly before `end_b`. Before the first update `RU` is
  None (no flag); a prior session's value is never used.
- §A8 Session-level net foreign value `NFV_d` (VND). NEO value fields are **not** used (they oscillate, NEO_FIELDS §5.11):
  - finished session: `NFV_d = foreign_buy_val_d − foreign_sell_val_d` from SSI `ref.daily_bar`;
  - current session (provisional): `NFV_d = Σ_b ΔNFV_b + Seed_d`, where `Seed_d = (seed_buy_vol − seed_sell_vol) · VWAP_first`, `VWAP_first` = interval VWAP of the first bar after the seed (NEO_FIELDS §5.13); flag `PROVISIONAL`.
  - `zA_day = rz(NFV_d | prior 60 finished-session NFV from SSI)`.
- §A9 Observation rules (what counts as a data point):
  - `no_trade` bar ⇒ `ΔNFV_b = 0` is a **real observation**: it enters baselines, `zA_b` and the CUSUM update.
  - Bars flagged `FOREIGN_SEED`, `PARTIAL`, `FEED_GAP`, `NO_DATA` ⇒ `ΔNFV_b = None`: excluded from baselines, CUSUM state carried unchanged, no alert. CUSUM resets at session start and carries across the lunch break.
  - Cold start: if fewer than 5 prior sessions, the §0.6 baseline is replaced by prior-session bars pooled ∪ bars of the same session strictly before `b` (expanding window), min 30 points, flag `WARMUP_SAME_SESSION`; alert severity capped at INFO.
  - `σ_1m(slot)` fallback when prior-session bars are insufficient: `σ_d / √225` (σ_d = robust std of daily log returns on adjusted SSI closes, 60 sessions), flag `SIGMA_FROM_DAILY`. Missing daily history → `NO_SIGMA` (no classification; never σ=0).
- §A10 Alerts:
  - **Explanation futures context** (context only, never a trigger; `foreign-flow-v6`): front-month
    foreign net in contracts and VND from the open, `Σ(ΔFB − ΔFS)` over its **60 s** bars with
    `end ≤ end_b`, where `b` is the explanation's own bar (`data_time_hcm`). One bar resolution
    only. With `bars-v2` (§0.4a) this equals the change of the contract's cumulative counters
    from the start of continuous trading to `end_b`; a bar nulled by a real reset adds nothing.
    None before the first bar.
  - **Hysteresis:** a classification alert is emitted only after the candidate **direction**
    (accumulation vs distribution) holds for ≥ `alert_min_hold_bars` consecutive 1-minute
    bars (config, default 3). The stored/displayed sub-class is the **latest** bar's
    (STEALTH / AGGRESSIVE / generic). Same-direction sub-class changes do **not** open a
    new alert; escalation STEALTH/generic → AGGRESSIVE keeps the existing bypass and
    links `parent_alert_id`.
  - Per-symbol cooldown (`cooldown_min`, default 10) is **per direction**: all buy-side
    classes share one cooldown, all sell-side share one. Re-entry within cooldown reopens
    the same alert row. `ended_at` = first bar where the held direction no longer applies
    (neutral / missing / flip completed).
  - **Direction flip:** the opposite CUSUM must exceed `h` **and** dominate for
    `alert_min_hold_bars` bars before the old alert ends and the new-side alert opens.
  - `FLOW_SPIKE` is a point alert (`ended_at = started_at`), suppressed while the symbol has an active classification alert; stores direction and ΔNFV.
  - Severity (engine): INFO (spike, or any alert during warm-up), WARN (classification), HIGH (classification AND `|zA_day| ≥ 2` in the same direction).
  - **UI display severity by multiple of threshold** (Overview “Diễn giải”; does not change stored
    engine severity): let `m = |signal| / threshold` with `threshold = h` (CUSUM, §A4) when the
    alert is a classification, else the alert’s configured threshold (default 4 for `|zA|`
    displays). Cut-offs (inclusive):
    - `m ≥ 1` → **INFO**
    - `m ≥ 3` → **WARN**
    - `m ≥ 10` → **ALERT**
    Plain-language line uses §A6 class labels + `m` (e.g. STEALTH_DISTRIBUTION →
    “Khối ngoại bán ròng đều đặn · zA … ≈ m× ngưỡng · giá chưa phản ứng”).
- §A11 Ranking (per minute, as-of): tier 1 STEALTH_*, tier 2 AGGRESSIVE_*, tier 3
  generic ACCUMULATION/DISTRIBUTION, tier 4 MIXED/none; within tier labelled-side
  CUSUM desc, then `|zA_b|` desc, then symbol asc; warm-up/degraded after peers in
  the same tier. Side-panel "CUSUM mạnh nhất" and the foreign conclusion name the
  same top symbols.

Rationale to cite: foreign investor flows carry information/price pressure in emerging markets (Froot, O'Connell & Seasholes 2001; Richards 2005); CUSUM (Page 1954); robust CUSUM winsorization (Hawkins & Olwell 1998); robust z (Iglewicz & Hoaglin 1993).

---

## §B Book Integrity / Liquidity Trap

Per snapshot t (continuous phases only), levels k = 1..3.
- §B1 `mid = (bid1 + ask1)/2`; `spread_ticks` per §0.1; `spread_bps = (ask1 − bid1)/mid · 1e4` (display).
- §B2 Depth: `Dbid = Σ_k qb_k`, `Dask = Σ_k qa_k` (shares); `Dbid_vnd = Σ_k pb_k·qb_k`, `Dask_vnd` analogous.
- §B3 Imbalance: `OBI = (Dbid − Dask)/(Dbid + Dask + ε)`; `WOBI` with weights `w_k = 1/k`. Both ∈ [−1, 1].
- §B4 Order flow imbalance (Cont, Kukanov & Stoikov 2014) on **each of L1–L3**,
  between t−1 and t. For level k (bid price/qty `bk`, ask `ak`):
  `e_b,k = 1[bk_t ≥ bk_{t−1}]·qbk_t − 1[bk_t ≤ bk_{t−1}]·qbk_{t−1}`;
  `e_a,k = 1[ak_t ≤ ak_{t−1}]·qak_t − 1[ak_t ≥ ak_{t−1}]·qak_{t−1}`;
  `OFI_t = Σ_{k=1..3} (e_b,k − e_a,k)`. Bar OFI = sum of `OFI_t` over
  intervals in the bar. (Levels beyond 3 are ignored.)
- §B5 Trade attribution between consecutive **accepted** snapshots t−1, t (F002: dedup + STALE_REGRESS excluded). `ΔV = cumvol_t − cumvol_{t−1}`, `ΔVal = cumval_t − cumval_{t−1}`, `VWAP_t = ΔVal/ΔV`.
  - Side: ask-side (buyer-initiated) if `VWAP_t ≥ a1_{t−1}` or `last_t ≥ a1_{t−1}`; bid-side if `≤ b1_{t−1}`; otherwise tick rule vs previous last (Lee & Ready 1991).
  - **Per-level allocation against a virtual book**: NEO updates the trade fields (cum_vol/last) and the book fields in different frames — trades often arrive 1–3 frames before the book that reflects them (observed VIC 2026-11-16 11:19:24.829–.996: cum_vol +4,400, +5,800, +7,600 on an unchanged book, then the book drops exactly those three levels). Keep per symbol a virtual book `V` = last observed book minus executions already allocated since that book was observed. For each interval, walk the opposite side of `V` from the best price outward, assigning `min(remaining ΔV, V(p))` per level until ΔV is exhausted or the next level price is beyond `last_t`; subtract the allocation from `V`. When a new book arrives, §B6 removals are measured against the previous **observed** book and `Exec(p)` is the sum of allocations to p since that book (so executions recorded before the book catches up are credited to the right levels). `V` resets to each newly observed book.
  - If the VWAP implied by the allocation differs from `VWAP_t` by more than one tick, or VWAP lies outside the t−1 book, the interval is `AMBIGUOUS_EXEC`: no cancellations are booked for it (§B7), and it is counted in the report.
- §B5a Book validity: an interval is skipped if either snapshot has NULL/empty/non-numeric L1, a crossed or locked book (`b1 ≥ a1`), or a phase outside CONT. Levels priced at ceiling/floor are flagged `PRICE_LIMIT_LEVEL` and excluded from §B8.
- §B5b Distance in ticks `dist(p, a1)` = number of tick steps between the two prices counted with the §0.1 tick table (correct across tick-size boundaries), never `(p − a1)/tick`.
- §B6 Removed depth (ask side; bid mirrored). Let `L_{t−1}` = ask price levels at t−1, `amax_t` = highest visible ask at t. For each p ∈ L_{t−1} with `p ≤ amax_t` (still inside the visible window): `Rem_p = max(0, q_{t−1}(p) − q_t(p))`, with `q_t(p) = 0` if p absent. `Removed_ask_t = Σ_p Rem_p`.
- §B7 Cancellations per level: `Cancel_t(p) = max(0, Rem_p − Exec_t(p))`; `Cancel_ask_t = Σ_p Cancel_t(p)` (0 for `AMBIGUOUS_EXEC` intervals). Bar cancel ratio: `CR_ask_b = Σ Cancel_ask / Σ Dask_{t−1}` over the bar. `zCR = rz(CR | Baseline(CR, slot))`.
- §B8 Wall disappearance — REPRICE vs PULL (ask side; bid mirrored). Wall: level p with `q ≥ pct90` of that symbol's level sizes (`wall_size_pct`), not `PRICE_LIMIT_LEVEL`. Presence: count **distinct book states** at (side, p) (identical consecutive frames do not increment); when age first crosses `wall_min_age_sec` / `l1_min_age_sec` while still present, count one persistence pulse so a flat wall can reach `wall_min_snapshots`. Require ≥ `wall_min_snapshots` **and** age ≥ `wall_min_age_sec` (default 1.0; L1 / touch uses `l1_min_age_sec`, default 3.0) from first_seen. **Aggressor-echo guard**: if Σ Exec at p (either side) over `[first_seen − 2 s, t1] ≥ 0.5 · q_{t0}(p)`, do not arm/emit (diagnostics `ECHO_SUPPRESSED`). At t1 (`t1 − t0 ≤ pull_max_seconds`), `GrossDrop(p) = q_{t0}(p) − q_{t1}(p) − Σ_{(t0,t1]} Exec_t(p)` (`q_{t1}(p)=0` if absent but still inside the visible window, §B6). **Confirm** (source / REPRICE dest / MULTI levels): within `max(stale_book_max_sec, 1.0)` after t1, on distinct accepted states, the level must not restore above `q_{t1}` (dest: qty at p* must stay ≥ `0.8·moved_qty`); if restored → STALE_BOOK flicker, suppress emit. Gross removals are never summed across snapshots.
  - **§B8.1 REPRICE** (same-side aggressive move). Within the same snap t1 or next accepted t1′ (≤ `reprice_look_max_sec`), let `Moved` be the largest qty gain at a more aggressive `p*` (bid: `p* > p`; ask: `p* < p`) not explained by §B5 exec at `p*`. Require `p*` within `reprice_max_ticks` of p and not crossing the opposite touch. `moved_qty = min(Moved, GrossDrop)`. If `moved_qty ≥ reprice_moved_frac · GrossDrop` (default 0.50) **and** next-snap confirm at destination: qty at `p*` on the snap after t1′ ≥ `0.8·moved_qty`, emit **REPRICE** with details `{t0,t1,side,price,new_price,moved_qty,cancelled_net=GrossDrop−moved_qty,wall_qty_t0,dist_*,bronze_refs}` (do not redefine top-level `qty` — keep `wall_qty_t0`). UI: 「dời giá tích cực」. Less-aggressive retreat (deeper than p) is **not** REPRICE; record informational `retreated_qty` on a PULL if applicable.
  - **§B8.2 PULL** (residual / phantom cancel). After §B8.1: with defaults `reprice_moved_frac=0.50` and `pull_removed_frac=0.80`, `Moved ≥ 0.5·GrossDrop` ⇒ `cancelled_net ≤ 0.5·q_{t0} < 0.8·q_{t0}`, so **REPRICE and PULL are mutually exclusive on one wall**. Emit PULL iff no REPRICE for this wall and `GrossDrop ≥ pull_removed_frac · q_{t0}` and (dist to touch decreased §B5b **or** p was the touch at t0 — §B8.3) and source-level next-snap confirm. Details must include `wall_qty_t0` and `net_cancel` (= GrossDrop); UI VND uses `net_cancel`. UI: 「rút lệnh (bẫy thanh khoản)」; if `at_touch`: 「rút lệnh tại giá tốt nhất」.
  - **§B8.3 L1 / touch.** Historically `dist(touch,touch)=0` made the dist-decreased gate drop all L1 walls. L1 walls **are eligible**. Tag `at_touch=true`. L1 PULLs **do** count toward §B11. For L1, §B8.2 condition (2) is “was touch at t0” instead of dist decrease.
  - **§B8.4 MULTI_LEVEL_PULL** (summary; **experimental**, `book.multi_pull_enabled` default **false** — NEO interleaved book states make multi-level attribution unreliable). When enabled: within `multi_pull_max_sec` on one side: ≥ `multi_pull_min_levels` **distinct prices** among the visible top-3 each with `GrossDrop ≥ multi_pull_level_frac · q_{t0}` (default 0.50). Per price, GrossDrop is from the earliest `q_{t0}` in the window to current qty (do not sum per-frame drops). **Every** counted level's age is wall-clock time since the level has **continuously** held `qty ≥ max(wall_pct90, 0.8·q_{t0})` (small qty changes do **not** reset age; wall persistence pulse does not substitute). Require age ≥ `wall_min_age_sec` (L1: `l1_min_age_sec`) and Σ GrossDrop ≥ that symbol's wall qty threshold (`pct90` / `wall_size_pct`) — if the threshold is unavailable, do not emit. **Level-shift guard**: if Σ qty across counted levels changes by < `multi_level_shift_frac` (default 0.10), suppress (`LEVEL_SHIFT_SUPPRESSED`) and quarantine those prices for `stale_book_max_sec`. Emit one MULTI_LEVEL_PULL `{side,levels[{price,gross_drop}],total_qty,total_vnd,bronze_refs}`. Per-level REPRICE/PULL still emit separately. **Does not** count toward §B11.
  - **Qty integrity**: at any (side, price), stored/virtual/wall qty and GrossDrop must be ≤ the max displayed top-3 qty at that price over the last `qty_max_lookback_frames` accepted frames (NEO leave/re-enter must not accumulate).
- §B8a Book reversion (NEO replica flicker, observed 2026-11-16: ~1.2 % of equity book changes are exact A→B→A reversions, cum_vol still monotonic so STALE_REGRESS misses them): an accepted snapshot B whose predecessor A and successor equal the same book state within 1 s is `STALE_BOOK`; it is excluded from §B5–§B9 (book deltas are computed A→A'). Requires a one-snapshot look-ahead; detection latency = one snapshot interval (documented).
- §B9 Resilience (equities only). A **sweep** on the ask side at interval (t−1, t] is: not `AMBIGUOUS_EXEC`, §B5 allocation consumed the whole t−1 L1 ask queue (`Exec_t(a1_{t−1}) ≥ q_{t−1}(a1_{t−1})`), and `a1_t > a1_{t−1}` (the best ask moved up). Pre-sweep reference: `s_pre = spread_ticks_{t−1}`, `Q_pre = q_{t−1}(a1_{t−1})`. `τ_rec` = seconds until the **first** accepted snapshot u > t with `spread_ticks_u ≤ s_pre` AND `a1-queue_u ≥ 0.8·Q_pre` (best-quote recovery; visible 3-level depth is NOT used because the window refills mechanically from deeper levels as soon as L1 is consumed). Censored at 120 s (`CENSORED_CAP`) or at CONT phase end (`CENSORED_PHASE` — never carried across the lunch break or into ATC). Lower bound `τ_lb` = τ_rec if recovered, 120 s if `CENSORED_CAP`, elapsed time if still recovering or `CENSORED_PHASE`; always `τ_lb ≤ 120`. Bar metric = median τ_lb over sweeps that ended in the bar. Rationale: best-quote resiliency after a liquidity shock (Large 2007; Foucault, Kadan & Kandel 2005).
- §B10 Fragility flag `THIN_BOOK`: `pct(D_vnd_total | baseline) ≤ 0.10` AND `spread_ticks ≥ 2`.
- §B11 **LIQUIDITY_TRAP** (rule, no weights), equities only, evaluated at each 1-minute bar close: within the 5-minute window ending at that bar on one side, `≥ 2` pull events on that side AND `zCR ≥ 3` on that side. Severity WARN; HIGH if also `THIN_BOOK` on the opposite side or `τ_lb` of the latest same-side sweep in the window `> pct90` (a phase-censored τ_lb below pct90 is unknown, not slow). Warm-up (§A9 rule) → INFO. Explanation lists the events.
- §B12 Trap alerts: key = symbol + LIQUIDITY_TRAP + side; edge-triggered; cooldown 10 min on event time; re-entry within cooldown reopens; `ended_at` = close of the first bar where §B11 fails; active at CONT phase end → `ended_at` = phase end + `ENDED_BY_PHASE`; severity increase bypasses cooldown with `parent_alert_id` (§A10 pattern). Simultaneous bid and ask traps are cross-linked.
- §B13 `THIN_BOOK` (§B10) must be computed before §B11 (it is an input of the severity rule).
Limitations to state: 3 visible levels only; snapshots, not order-by-order; removal outside the visible window is unobservable; attribution of trades to levels is approximate. **§B8.4 MULTI_LEVEL_PULL is experimental** (`multi_pull_enabled` default false): NEO interleaved book states (alternate top-3 views of the same book) make multi-level cancel attribution unreliable. **Engine `config_hash`** hashes `analytics.yaml` + `market_rules.yaml` **without** the `holidays` list — adding a future holiday must not invalidate past days; the per-day engine fingerprint includes `is_trading_day(D)` and the phase-table hash instead.

---

## §C Pre-trade Impact & Limit Gate

Inputs: symbol, side s ∈ {+1 BUY, −1 SELL}, target notional `N` (VND) or quantity, `as_of` (default latest data time), participation cap `ρ` (default 0.10), limit price (optional).
Reference data: latest **accepted** equity snapshot ≤ `as_of` (F002/F005 path: dedup, STALE_REGRESS and STALE_BOOK excluded; prices rounded to tick; ceiling/floor from the snapshot). NEO `stockInfo` is change-driven (illiquid names routinely silent 20–40 s while the feed is healthy), so a quiet symbol is **not** stale by itself. `STALE_BOOK_ASOF` iff (a) `as_of` falls in a FEED_GAP / disconnect interval from `_conn` events, or (b) no frame from **any** `stockInfo` symbol on the connection in the 10 s before `as_of` (feed silent), or (c) the symbol's own last frame is older than 30 min during CONT (pathological). Always report informational `book_age_s` (= `as_of −` last received frame for the symbol, counting F002 byte-identical dedup confirms) and the symbol's session-to-date p99 inter-frame gap. ATO/ATC or non-numeric L1 → `INDICATIVE_ONLY`; `ADV20_vnd = mean(total_match_value)` over the last 20 sessions and `σ_d` (robust std of daily log returns on **adjusted** closes, 60 sessions) from SSI history up to d−1; share-equivalent `ADV20 = ADV20_vnd / P_ref` (value-based so corporate actions that change share counts do not distort it); intraday expected volume per slot `EV(slot) = median(vol_b | Baseline)` from F003 1-minute bars of prior sessions (§0.6, ≥ 5 sessions); otherwise `EV(slot) = ADV20 / 225` (flat profile), flag `FLAT_PROFILE`. Missing ADV20 or σ_d → `DATA_MISSING`.

- §C1 Quantity: `Q = floor(N / (P_ref · lot)) · lot`, `lot = 100`, `P_ref = a1` for BUY / `b1` for SELL.
- §C2 Visible walk (BUY uses asks): fill `x_k = min(Q_rem, qa_k)` at `pa_k` for k = 1..3 (stop at limit price / ceiling). `Q_vis = Σx_k`, `VWAP_vis = Σx_k·pa_k / Q_vis`, `cost_vis_bps = s·(VWAP_vis − mid)/mid·1e4`.
- §C3 Total impact model (square-root law; Almgren et al. 2005, Tóth et al. 2011): `I_bps(Q; κ) = 0.5·spread_bps + κ · σ_d · √(Q / ADV20) · 1e4`, report κ ∈ {0.5, 1.0} as a range `[I_lo, I_hi]`. Cost VND = `I_bps/1e4 · Q · mid`.
  Impact `I_bps` is **ρ-independent** (participation enters only the schedule §C5).
  UI cost surface therefore must **not** plot raw `I_bps(Q, ρ)` (flat in ρ). Instead plot
  **impact vs notional × time-of-day** (I_bps mid vs N for each CONT slot's EV-scaled
  ADV proxy), with axes labelled in bps and phút for the companion cost-curve.
  *(Optional future — pending owner approval: total expected cost =
  impact + timing risk `σ_d·√(T/session)·k` with `T` from ρ; do not ship without approval.)*
- §C4 Band feasibility: expected average price `P̂ = mid·(1 + s·I_hi/1e4)`; if BUY and `P̂ > ceil` (SELL and `< floor`) → flag `BAND_BREACH_LIKELY`; the fraction fillable inside band reported.
- §C5 Schedule: from `as_of` slot s0, cumulative capacity `Cap(m) = Σ_{j=0}^{m−1} ρ·EV(s0+j)`; `minutes = min m: Cap(m) ≥ Q`; if remaining session capacity < Q → `days ≈ Q / (ρ·ADV20)` and flag `MULTI_DAY`.
- §C6 Limit gate (configs/limits.yaml), each check returns PASS/WARN/REJECT + measured value + threshold:
  `ORDER_NOTIONAL_MAX`, `PARTICIPATION_ADV` (Q·P_ref / ADV20_vnd), `POST_TRADE_WEIGHT` (single name), `POST_TRADE_HHI`, `POST_TRADE_TOP3`, `LIQUIDITY_DAYS` (post-trade position / (ρ·ADV20)), `BAND`, `LOT`, `CASH` (BUY: cash ≥ Q·P̂·(1+fee)), `SELLABLE` (SELL: settled qty — T+2), `RESTRICTED`, **`DATA_QUALITY`**. Overall = worst result.
  - **`POST_TRADE_WEIGHT` / HHI / Top3**: mark each holding at its own last/mid at `as_of` (never mark other names at the order mid). Post-trade qty for symbol S = `settled + unsettled + working BUY remaining qty(S) + Q` (BUY) or that sum minus `Q` (SELL, floored at 0). `w_S = q_S·P_S / NAV` with `NAV = cash_after + Σ q_i·P_i` (§R). Working BUY reserves of other symbols affect cash only.
  - `DATA_QUALITY`: REJECT if `DATA_MISSING`; WARN if any of `INDICATIVE_ONLY`, `STALE_BOOK_ASOF`, `VISIBLE_DEPTH_UNRELIABLE`; else PASS (measured value = flag list).
  - Portfolio source absent → CASH, SELLABLE, RESTRICTED, POST_TRADE_*, LIQUIDITY_DAYS = REJECT (`PORTFOLIO_MISSING`); impact/schedule still computed. A portfolio file that exists but fails validation is a configuration error (fail fast at load).
- §C6a Book-integrity context (F005), flags only, no haircuts: if a pull event (§B8) hit the consumed side within the 5 minutes before `as_of` → `VISIBLE_DEPTH_UNRELIABLE` with pulled qty/VND; also report active LIQUIDITY_TRAP, THIN_BOOK and session-median τ_lb for that side.
- §C6b Input errors (no §C7, not audited): `INVALID_INPUT` (both/neither notional and quantity, quantity not a positive multiple of 100, notional ≤ 0, invalid side); `UNSUPPORTED_SYMBOL` (futures, or ticker not in the `as_of` date's universe).
- §C7 Output contract: `{Q, Q_vis, pct_vis, VWAP_vis, cost_vis_bps, impact_bps:[lo,hi], cost_vnd:[lo,hi], minutes|days, flags[], checks[], inputs_echo, data_as_of, source:"NEO"}`.

## §S Simulation & TCA
- §S1 Sim fills (taker, no queue model), equities only, CONT phases only (paused over lunch; no ATO/ATC fills), on the accepted stream (dedup, STALE_REGRESS, STALE_BOOK excluded). For each interval (t−1, t] after `arrival_ts`, with `ΔV_market_t = Δcum_vol ≥ 0`:
  - Participation (lot-aware credit): each order accumulates `credit += ρ·ΔV_market_t` across CONT intervals after arrival; user orders on a symbol also share an accumulating `B += ρ_portfolio·ΔV_market_t` (limits.yaml), allocated by (`arrival_ts`, `order_id`). Allowance this interval = `round_lot(min(Q_rem, credit, B_rem))` (research_mode: own credit only, no shared B). Fill only when allowance ≥ lot (100 HOSE); subtract filled qty from the order credit and from B. Credit never exceeds Σ ρ·ΔV over elapsed CONT intervals minus prior fills (no look-ahead).
  - Liquidity: walk the opposite side of the §B5 virtual book at t−1 within limit and band (never above ceiling for BUY / below floor for SELL). User orders on a symbol share and deplete one virtual book; each `research_mode` order uses an isolated copy.
  - Phantom guard: at level p the fillable qty ≤ the part of `q_{t−1}(p)` that is still present at t or was executed by the market at p in (t−1, t]; the refused remainder is `PHANTOM_REFUSED` (reported per order). Split for reporting: `refused_at_pull` = refused qty/VND at a level that matches an F005 §B8 PULL event (same symbol, book side, price; refusal time t ∈ (t0, t1] of the event); `refused_cancel` = all other refused liquidity (vanished without trades, not part of a pull). Totals `phantom_refused_qty/vnd` = sum of both (compat).
  - `fill_t = min(Q_rem, lot-rounded credit allowance, guarded walk qty)`. Stop when filled or at the last CONT snapshot → `PARTIAL_EOD`.
- §S1a Gate: user orders become WORKING only if F006 overall ∈ {PASS, WARN}; REJECT → `REJECTED` (F006 result stored, no fills). `research_mode` batch orders bypass the gate, store `gate_overall`, and never touch the simulated portfolio.
- §S1b Reserves (user orders): `P̂_hi = mid_dec · (1 + s·I_hi/1e4)` (same as §C4; I_hi already includes half the spread). BUY reserve at submit `R = Q · P̂_hi · (1 + fee_rate)`; SELL reserve = Q from settled qty. On each fill: BUY `cash −= notional_fill + fee_fill`, SELL `cash += notional_fill − fee_fill − tax_fill`; reserve shrinks pro rata `R·(1 − Q_filled/Q)`; bought qty is unsettled until T+2 on the trading calendar. Terminal (FILLED/PARTIAL_EOD/CANCELLED) releases the rest. F006 views: `available_cash = cash − Σ open BUY reserves`, `sellable = settled_qty − Σ open SELL reserves`.
- §S1c `SELF_CROSS` (added to §C6): REJECT if a WORKING user order on the opposite side exists for the same symbol.
- §S2 Fees: `fee = rate_side · notional` (configs/fees.yaml; sell tax 0.1% applied to SELL notional). Values configurable; cite source in README.
- §S3 TCA: `P_dec` = mid at decision; `P_arr` = mid at arrival; `P_exec` = fill VWAP.
  `IS_bps = s·(P_exec − P_dec)/P_dec·1e4`; `Delay_bps = s·(P_arr − P_dec)/P_dec·1e4`; `Arrival_bps = s·(P_exec − P_arr)/P_arr·1e4`; `Fee_bps = fee/notional·1e4`; `Opp_bps = s·(P_end − P_dec)/P_dec · Q_unfilled/Q · 1e4` (Perold 1988).
  Also report `refused_at_pull_qty/vnd` and `refused_cancel_qty/vnd` (§S1 split) alongside total `phantom_refused_*`.
- §S4 Forecast accuracy: `err = IS_bps_realized − mid(I_lo, I_hi)`; report MAE, bias, coverage `P(I_lo ≤ IS ≤ I_hi)`.
  Per order `refused_share` (at_pull / cancel) = `refused_*_qty / (filled_qty + refused_at_pull_qty + refused_cancel_qty)` reported as % (0 if denom=0). Per bucket: mean and p90 of each share %. Raw `refused_*_qty/vnd` kept on per-order JSON (not as bps of notional).
  - Primary table by participation `Q·P_ref/ADV20_vnd`: [0,1%), [1,5%), [5,10%), [10,25%), [25%,∞); secondary by notional (bn VND): [0.5,2), [2,5), [5,10), [10,20]; both also split by `gate_overall`. Notionals sampled log-uniform over 0.5–20 bn at random CONT times with a fixed seed; cells with n < 20 marked insufficient; fewer than 5 sessions → whole table PRELIMINARY.
  - Known bias: replay is open-loop (the simulated order does not move later prices), so realized IS lacks permanent impact and is biased low relative to the square-root forecast.

## §R Portfolio risk
- `NAV = cash + Σ q_i·P_i`; `w_i = q_i·P_i/NAV`; `HHI = Σ w_i²`; `TopK = sum of K largest w_i`.
- `LD_i = |q_i|·P_i / (ρ·ADV20_vnd_i)`; portfolio `max LD`, `Σ|w_i|·LD_i`.
- `β_i` = OLS slope of daily log returns (adjusted closes) on VN30 index returns (`ref.daily_bar` index_value), target 120 sessions from SSI; fewer than 60 usable pairs → `β = 1`, flag `BETA_DEFAULT`; 60–119 → estimate with flag `BETA_SHORT`; stress `ΔNAV = Σ q_i·P_i·β_i·shock`, shocks −5/−10/−15%; liquidity stress: spread ×2 → extra exit cost `Σ |q_i|·P_i·spread_bps_i/2/1e4`.

## §Q Reconciliation NEO ↔ SSI
Per symbol per session: close, total volume, total value, foreign buy/sell value. `dev_rel = |x_NEO − x_SSI| / max(|x_SSI|, ε)`. Tolerances (configs): price 0 ticks, volume 0.5%, value 0.5%, foreign 2%. Per-minute: cumulative volume at minute end, tolerance 1% (timestamp alignment ±1 bar). Results to `ops.recon_result`; NEO always kept as primary.

## Threshold provenance (for the report)
| Threshold | Value | Basis |
|---|---|---|
| robust z spike | 3.5 | Iglewicz & Hoaglin modified-z convention |
| CUSUM k, h | 0.5, 4 | standard ARL design for 1σ shift detection |
| stealth c | 1.0 σ_run | price move within one standard deviation of normal |
| pull: wall size | pct90, 0.8 removed, 60 s | rule-of-thumb; sensitivity analysis reported |
| ρ | 10% | common institutional participation cap |
| κ | 0.5–1.0 | empirical square-root-law range in literature |
All thresholds live in `configs/analytics.yaml`; the event study reports sensitivity over a grid.

## §D Basis monitor (VN30F1M − VN30)
- §D1 Alignment: on each bar grid point, `F_b` = last futures trade (or mid if no trade in bar, flagged), `I_b` = last VN30 index value at or before bar end. Either leg older than 30 s → None + `STALE_LEG`.
- §D2 `basis_pts = F_b − I_b`; `basis_bps = basis_pts / I_b · 1e4`.
- §D3 Days to expiry `T` (calendar days, expiry = contract last trading day from NEO instrument data); `carry_ann = (basis_pts / I_b) · 365 / max(T, 1)`.
- §D4 `pct_D = pct(basis_bps | Baseline(basis_bps, slot))` using prior sessions with the same contract-relative position (T bucket: ≤3, 4–10, >10 days) when ≥ 5 such sessions exist, else all prior sessions (flag).
- §D5 Alert `BASIS_EXTREME` when `pct_D ≥ 0.975` or `≤ 0.025` for ≥ 3 consecutive 1-minute bars AND futures 1-minute volume ≥ its slot median; cooldown 15 min; explanation: basis, percentile, T, carry, volume confirmation.
Rationale: basis reflects cost of carry, expectations and arbitrage frictions (cost-of-carry model; for VN30F context cite local studies if used).
