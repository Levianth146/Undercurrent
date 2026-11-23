# Limitations (kept next to each metric; summarized in report chapter 8)

- Data window: N recorded sessions (state the exact date range and count in the report); baselines and event-study samples are small; results are indicative, not statistically conclusive.
- Order book: only 3 visible levels as snapshots; order-by-order events, hidden/iceberg orders and removals outside the visible window are unobservable (affects §B6–B11).
- Trade side attribution is approximate (Lee-Ready on snapshots); NEO often publishes cum_vol before the book that reflects those trades — §B5 uses a virtual book so delayed book updates are not booked as cancels.
- Module B (F005): `LIQUIDITY_TRAP` is a descriptive “dấu hiệu thanh khoản ảo” rule (pulls + zCR), not proof of spoofing; warm-up / degenerate baselines suppress or downgrade; futures emit book metrics but never traps/events; resilience τ is censored at 120 s or CONT phase end; §B8a `STALE_BOOK` needs one-snapshot look-ahead (detection latency ≈ 1 equity snapshot); pulls use net cancel + next-snap confirm so replica flicker does not accumulate gross removals. §B8 REPRICE is inferred from same-side aggressive qty appearance (cannot distinguish the same participant moving vs a new order arriving); L1 / `at_touch` events measure cancel-at-touch, not “wall yanked as price approaches”. MULTI_LEVEL_PULL is a summary only and does not feed §B11.
- Foreign flow: provider definitions/latency may differ; if polled via REST it is near-real-time (~15 s).
- Module A (F004): ΔNFV uses F003 bar Δvol×VWAP only (NEO foreign value fields ignored); cold-start `WARMUP_SAME_SESSION` / `SIGMA_FROM_DAILY` caps severity; room fields are as-of carries and may be NULL; day NFV is PROVISIONAL until SSI daily settles; futures foreign is explanation context only.

- Impact model: square-root law with literature κ range, not calibrated on own executions; visible-book walk only covers 3 levels.
- Pre-trade EV(slot): when fewer than 5 prior F003 sessions exist for a symbol, schedule uses a **flat** ADV20/225 profile (`FLAT_PROFILE`); real intraday volume is U-shaped (F013 may later backfill SSI 1-minute volumes).
- Simulation: taker-only fills, no queue position, no market reaction to our own simulated orders.
- Open-loop TCA bias (FORMULAS §S4): replay does not move later market prices, so realized IS lacks permanent impact and is biased **low** vs the square-root forecast (which includes it). Virtual-book depletion is the only feedback modelled; accuracy tables must label coverage/bias with this caveat.
- Fees/taxes: `configs/fees.yaml` rates are placeholders citing the VPBankS NEO retail schedule shape (broker fee + SELL tax 0.1%); replace with the published schedule before non-demo use.
- Not investment advice; no real orders are ever placed.
