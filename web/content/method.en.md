# Method & limits

Academic analysis tool, not investment advice.

## Three product questions

Undercurrent answers three Vietnam market-structure and execution questions:

- **A — Foreign Flow Radar:** Is foreign money **quietly** accumulating or distributing? Signals from per-bar $\Delta NFV$, robust $z$, and two-sided CUSUM.
- **B — Book Integrity:** Is the visible L3 book a **liquidity trap** (phantom walls pulled)? Virtual book, net pull, wall events, and post-sweep resilience $\tau$.
- **C — Pre-trade Impact & Limit Gate:** If I trade notional $N$ VND **now**, what cost (bps), schedule with participation $\rho$, and do simulated limits pass?

Analytics, alerts, risk, and execution numbers are **NEO-primary**; SSI supplements daily history and reconciliation only.

## Data sources & pipeline

```
NEO WebSocket/REST (realtime)
  → bronze (raw, run_id)
  → silver (tick/qty/phase normalization)
  → engine replay / live (event clock)
  → API → console
```

- **NEO:** `stockInfo` snapshots (3 bid/ask levels), cumulative trades, foreign room; `timestamptz` storage, `session_date` in `Asia/Ho_Chi_Minh`.
- **SSI FastConnect:** `ref.daily_bar` (ADV20, $\sigma_d$, finished-session NFV), reference; never silently substitutes NEO intraday gaps.
- **Replay determinism:** the engine reads time only from the event stream; same bronze + `config_hash` → same outputs (hashes exposed on the API).
- **Baselines:** prior sessions only (`d' < d`); warmup when fewer than {{analytics.baseline.min_sessions}} clean sessions (pooled slots, `WARMUP_BASELINE` flag).

## Module A — Foreign Flow Radar

**Per-bar foreign value flow** (FORMULAS §A1–§A3):

- $\Delta NFV_b = \Delta FB_b - \Delta FS_b$ (VND), from monotonic foreign share deltas × interval VWAP—not raw oscillating NEO value fields.
- **Robust z:** $z_A = (\Delta NFV - \mathrm{median}) / \mathrm{scale}$, $\mathrm{scale} = \max(1.4826\cdot\mathrm{MAD}, \mathrm{IQR}/1.349, s_{\mathrm{floor}})$; floor $s_{\mathrm{floor}} = {{analytics.foreign_flow.s_floor_vnd}}$ VND.
- **Info spike:** $|z_A| \ge {{analytics.foreign_flow.spike_z}}$ without a CUSUM run.

**CUSUM** (§A4, session reset, winsorize $|z| \le {{analytics.foreign_flow.cusum.z_clip}}$):

- $S^+_b = \max(0, S^+_{b-1} + \tilde z_b - k)$, mirrored $S^-$; $k = {{analytics.foreign_flow.cusum.k}}$, run threshold $h = {{analytics.foreign_flow.cusum.h}}$.
- Accumulation when $S^+ > h$; distribution when $S^- > h$.

**Classes** (§A6): STEALTH vs AGGRESSIVE (via $|R_{run}|$ vs $c\cdot\sigma_{run}$, $c = {{analytics.foreign_flow.stealth_c}}$), foreign share $\ge {{analytics.foreign_flow.fshare_min_pct}}$ (empirical pct); `FLOW_SPIKE` on z-only exceedance.

**Warmup / quality:** `no_trade` bars count; `FEED_GAP`/`PARTIAL` skip CUSUM; below {{analytics.baseline.min_points}} baseline points → `INSUFFICIENT_BASELINE`; alert cooldown {{analytics.foreign_flow.cooldown_min}} min.

## Module B — Book Integrity

**Virtual book** (§B5): allocate trades to opposite-side levels on virtual state $V$ (NEO often updates trades 1–3 frames before the book); cancellations are depth removed not explained by executions.

- **Net pull / wall** (§B8): level size $\ge$ pct{{analytics.book.wall_size_pct}} of the level-size distribution, visible $\ge$ {{analytics.book.wall_min_snapshots}} consecutive accepted snapshots; pull within {{analytics.book.pull_max_seconds}} s if net cancel $\ge$ {{analytics.book.pull_removed_frac}} × initial size.
- **STALE_BOOK** (§B8a): A→B→A within {{analytics.book.stale_book_max_sec}} s—excluded from book deltas (replica flicker).
- **Cancel / trap** (§B10–§B11): `THIN_BOOK` when depth pct $\le$ {{analytics.book.thin_book_depth_pct}} and spread $\ge$ {{analytics.book.thin_book_spread_ticks}} ticks; `LIQUIDITY_TRAP` when $\ge$ {{analytics.book.trap_min_pulls}} pulls and $z_{CR} \ge {{analytics.book.trap_cancel_z}}$ in a {{analytics.book.trap_window_min}} min window.
- **Resilience** (§B9): after an L1 sweep, $\tau$ = seconds until spread and L1 queue recover $\ge$ {{analytics.book.resilience_recovery_frac}} of pre-sweep; censored at {{analytics.book.resilience_censor_sec}} s.

*Limits:* three visible levels only; no iceberg; depth outside the window is unobservable.

## Module C — Pre-trade & Limit Gate

**L1–L3 walk** (§C2): fill up to three opposite-side levels; report `cost_vis_bps` and visible shortfall.

**Square-root impact** (§C3): $I_{\mathrm{bps}}(Q;\kappa) = 0.5\cdot\mathrm{spread\_bps} + \kappa \cdot \sigma_d \cdot \sqrt{Q/\mathrm{ADV20}} \cdot 10^4$; report $\kappa \in [{{limits.impact_kappa}}]$.

**Schedule** (§C5): default participation $\rho = {{limits.participation_rate}}$; `EV(slot)` from 1-minute volume baselines, else ADV20/225.

**Limit checks** (`configs/limits.yaml`, §C6):

| Check | Threshold (warn / reject) |
|-------|---------------------------|
| Order notional | {{limits.order_notional_max_vnd}} VND |
| Participation vs ADV20 | {{limits.participation_adv}} |
| Post-trade weight | {{limits.post_trade_weight}} |
| HHI | {{limits.post_trade_hhi}} |
| Top-3 concentration | {{limits.post_trade_top3}} |
| Liquidity days (LD) | {{limits.liquidity_days}} |

Book context: pull on consumed side within 5 min before `as_of` → `VISIBLE_DEPTH_UNRELIABLE` (flag only).

## Simulation & TCA

- User orders are **simulated only** (`is_simulated`); no real NEO order endpoints.
- Taker fills on the accepted stream, participation $\rho$ and shared `rho_portfolio = {{limits.rho_portfolio}}`; walk the §B5 virtual book; phantom liquidity → `PHANTOM_REFUSED`.
- **TCA:** IS, Delay, Arrival, Fee bps vs §C impact band.
- **Open-loop bias:** replay does not move subsequent market prices—realized IS lacks permanent impact and is typically **biased low** vs the square-root forecast (§S).

## Data quality checks

- Crossed/locked book, off-tick, band mismatch, cumulative resets (`CUM_RESET`).
- `STALE_REGRESS`, frame dedup, `STALE_BOOK`, `FEED_GAP` intervals.
- DQ latency EXCHANGE→recv and session completeness; degraded states on the API envelope (OK / DEGRADED / STALE / NO_DATA).

## Known limitations

1. **Three-level** snapshots only—no order-by-order feed, no iceberg visibility.
2. **Intraday history** on demo/fixtures from about **2026-11-16**; long baselines depend on SSI next-day bars.
3. **SSI lag** for daily ADV20, $\sigma_d$—not used to backfill NEO intraday silently.
4. **Warmup** for new symbols or few clean sessions: alerts capped at INFO, pooled baselines.
5. Trade-to-level attribution is **approximate** when VWAP sits outside the spread or off tick (`AMBIGUOUS_EXEC`).

## Glossary

| Term | Meaning |
|------|---------|
| $\Delta NFV$ | Per-bar net foreign buy−sell value (VND) |
| OBI | Order book imbalance |
| OFI | Cont–Kukanov–Stoikov flow imbalance on L1–L3 |
| ADV20 | Mean matched value over 20 sessions (SSI) |
| $\sigma_d$ | Robust daily log-return scale (adjusted SSI) |
| CUSUM | Two-sided cumulative sum on standardized $z_A$ |
| IS | Implementation shortfall vs decision price |

## Disclaimer

**Academic analysis tool, not investment advice.** Outputs depend on NEO feed quality, model assumptions, and threshold config at run time. No real market orders are placed.