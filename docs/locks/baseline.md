# Perf baseline (pre-optimization capture)

Session: 2026-11-16 … 2026-11-18. Engine: `--mode REPLAY --dry-run` (full bronze decode, no DB write). Measured 2026-11-19.

## Engine wall times (dry-run, no accepted cache)

| date | wall_s | frames | bars_hash (prefix) |
|------|-------:|-------:|--------------------|
| 2026-11-16 | 449.9 | 1_350_992 | `sha256:1fa3c0f5…` |
| 2026-11-17 | 468.1 | 1_447_271 | `sha256:47b0da96…` |
| 2026-11-18 | 504.9 | 1_541_138 | `sha256:8ac1a560…` |

## Hash lock v1 (history — embeds run_id/git)

Kept for audit only. Do not use for new acceptance gates.

| date | bars_hash | metrics_alerts_hash | book_events_alerts_hash |
|------|-----------|---------------------|-------------------------|
| 2026-11-16 | `sha256:1fa3c0f507855f77fcfabc9d8f6673c93d70eb0d3ecee3f29cd6df6bf8fb0ded` | `b91f44faab93440e6aa88b9d68a3f495007e0f269de7d45924fd3a5c9a37ce61` | `81f4928ac938f21ca7aa26a6ed711272427ad10b5f540f21eaea2beca1a4d488` |
| 2026-11-17 | `sha256:47b0da9650ab43bbe95c04f78021cb2ab2bbb917f9e9339065abbd5cbb1ab035` | `aa9899fc5c814c8c9b967c3b8c20ddfcfaf57937327f81d84a796f45d63d85da` | `d68cd35a6abd282dc34ea7ec4ce796ccd1a4bfd3ca8360b783910805d0948608` |
| 2026-11-18 | `sha256:8ac1a560b70c28d1e5d2db3ff6660a436b7d020a556c3e9d64b4a71e652a26e6` | `508bab520aab4a21c749f6a1de9e0dd2cbe6a807c0e3cfb9c93cda6a4506ce56` | `2c43286b3f3791f2849f0bdeb45e7656559a674e3755a9d4017464c031994146` |

## v2 content hash (approved by Nam 2026-11-19)

Omits run-scoped fields (`run_id`, git sha, `created_at`, serial ids, …); **keeps** `config_hash`.
Proven: current HEAD vs `git_sha=ced1fdd4ba1d` → **identical** for all three dates (`reports/perf/_ab_hash_v2_results.json`).
`bars_hash` unchanged from v1 (bars had no run-scoped keys). `tca_hash` payload already content-only.

| date | bars_hash | metrics_alerts_hash | book_events_alerts_hash |
|------|-----------|---------------------|-------------------------|
| 2026-11-16 | `sha256:1fa3c0f507855f77fcfabc9d8f6673c93d70eb0d3ecee3f29cd6df6bf8fb0ded` | `ccbf7204b3af3d46b90546d37cf8cd3f16ea593f8dc7e186654a15a23777e16a` | `3a7f70e7646bb0fdc942647231c5241e94cf0698dfd802e1f1320612315bb240` |
| 2026-11-17 | `sha256:47b0da9650ab43bbe95c04f78021cb2ab2bbb917f9e9339065abbd5cbb1ab035` | `2bcbbf920ceb20ee37351bc99636bd0169816b0a9e339627c5449c675aea98c7` | `ac1a99eb2523eb2a7f0bfb8740f79f82fb675e19aaf2105809cf1fef5afc6b01` |
| 2026-11-18 | `sha256:8ac1a560b70c28d1e5d2db3ff6660a436b7d020a556c3e9d64b4a71e652a26e6` | `fb605fef6b3eb6c0daad8d0633f5da304c320d74a13d12d6b8b87e5be05a491e` | `e7ab3fdaa2ceeefb7f6c7473aa83067428bf378054ab7f73ef6929b59c186eb5` |
| 2026-11-19 | `sha256:e87a64bce47297e0441a01a3cfaa2f9d0b6280c3edce84ff34819367c2dcaf03` | `d253b3e835eab02f19883a4d48c54b85d6dd8612e9c20c1bd870383f5d21c4ce` | `a6033d1d5a7fbaf9c7431f219e8f7e9a3ba1b0f8ad77e4d5c2b55562de3af852` |
| 2026-11-20 | `sha256:4668755043607e38493855ebed826b7f77c7b4d8c8135ac4da55dac58243a69b` | `da3ab7586d4646696252b840920cced1faf96ea4ca9783b7206af4f429206f73` | `e2e8d27952ff8a3a80a32de1d386aa96fa988ee94675d7b953aaf803ed5d3fae` |

Day-19 locked after fingerprint/replace/DQ/perf fixes (see `day19.md`). Two dry-runs at lock time identical.

### Book hash re-lock v2 (approved Nam 2026-11-20)

`MODULE_LOGIC_VERSION["B"]` → `book-integrity-v2`. **Cause:** (1) PULL latch — emit once per `(side, price, wall.t0)` so residual depth does not re-fire; (2) `analytics.book_event.details` stored as a jsonb **object** (was double-encoded string) + `wall_qty_t0` in details; (3) report/UI labels wall-at-t0 / pulled-net.

| date | book_events_alerts_hash (prior) | book_events_alerts_hash (**current**) |
|------|--------------------------------|----------------------------------------|
| 2026-11-16 | `99bbd407…44ce706e` | `3a7f70e7646bb0fdc942647231c5241e94cf0698dfd802e1f1320612315bb240` |
| 2026-11-17 | `5f2efcf0…50253902` | `ac1a99eb2523eb2a7f0bfb8740f79f82fb675e19aaf2105809cf1fef5afc6b01` |
| 2026-11-18 | `ea8caa12…fbf3403d` | `e7ab3fdaa2ceeefb7f6c7473aa83067428bf378054ab7f73ef6929b59c186eb5` |
| 2026-11-20 | _(first lock)_ | `e2e8d27952ff8a3a80a32de1d386aa96fa988ee94675d7b953aaf803ed5d3fae` |

**Verified unchanged:** `metrics_alerts_hash` for 16/17/18/19; same 4 PULLs on 16–18 with `net_cancel` 6700 / 7000 / 479700 / 294500; day-20 has 3 PULLs (GAS 11000, VIC 8800, VIC 18600). Day-19 book hash **not** re-locked (0 PULLs; still prior lock).

### Day-18 Module A re-lock v2 (approved Nam 2026-11-19)

| | `metrics_alerts_hash` |
|--|--|
| v1 (superseded) | `915f934f788e39b6d5bfd811e1b704b1835adad57a6045d99c91afc53d68e9f7` |
| **v2 (current)** | `fb605fef6b3eb6c0daad8d0633f5da304c320d74a13d12d6b8b87e5be05a491e` |

**Cause:** at the original day-18 lock, `ref.daily_bar` had **no SSI rows for 2026-11-17**, so day-18’s ADV20/σ window (`session_date < 2026-11-18`) ended at 2026-11-16. After Nov-17 bars were filled, only `A.sigma_run` (+ 9 Module A alerts) moved. Causal proof: delete Nov-17 → hash returns to v1; restore → v2. Details: `reports/perf/a18_drift.md`.

**Why Nov-17 bars were missing originally**

1. SSI backfill `reports/ssi/backfill-2026-11-17-1511.md` (15:11 ICT) lists **2026-11-17 under Missing vs calendar for every equity** (32/32). Bronze `bronze/2026-11-17/SSI/` still only carries daily rows through **2026-11-16** — same-day equity daily was not in the SSI response at fetch time.
2. Still missing for equities in `reports/ssi/backfill-2026-11-18-1531.md` (indices VNINDEX/VN30 already had 2026-11-17).
3. Filled by `reports/ssi/backfill-2026-11-19-1652.md` (Missing: none) → day-19 ingest wrote the 32 SSI rows (`xmin` later than 16/18/19).
4. Cycle `ssi` stage only counts existing bronze files (does not call SSI). No `reason=USAGE` / `missing optional extra [ssi]` exit log found for the 2026-11-17 cycle; the gap is the SSI **Missing vs calendar** / late same-day daily publication, not a lookahead bug.

`bars_hash` / `book_events_alerts_hash` for 2026-11-18 unchanged.

`tca_hash`: per-order (no research orders in this dry-run baseline). Aggregate after REPLAY with sim orders recorded separately in `after.md` when present. Canonical restore order **42** TCA lock: `47962656f1354f42a48472041d7ea2782df803d6ae768fab536ec89b68e1236c`.

### Book hash re-lock v7 (approved Nam 2026-11-24)

`MODULE_LOGIC_VERSION["B"]` → `book-integrity-v7`. Engine `config_hash` → `5ea6cc7012bd…` (was `fbb3b29176e1…`).

**Changelog B v2→v7:** REPRICE; L1 / `at_touch`; distinct-state + time age; echo guard; A→B→A confirm; level-shift guard; MULTI experimental (`multi_pull_enabled` default **false**); holidays excluded from config hash (`is_trading_day` in fingerprint).

**Verified:** bars + Module A content equal prior lock configs with only `config_hash` remapped old→`5ea6cc70…`; PULL/REPRICE/day identical to v6 (`fbb3`); **0** MULTI under `5ea6cc70`; order **42** `tca_hash` `47962656…`; fills under `5ea6cc70` only on 2026-11-16; DQ ERROR 16..23 = 0; 2026-11-24 `SKIPPED_NON_TRADING`.

| date | book_events_alerts_hash (**v7**) |
|------|----------------------------------|
| 2026-11-16 | `b4df8c3d19bb5dfd3c8ca87f248318f304641ffd489a434a40a58ae05a0c3803` |
| 2026-11-17 | `5aa65ff55ffad5a6713abe5b5c325650a70a816e11dfad99e1628a5cc6490e66` |
| 2026-11-18 | `175e07710862de33ed7126b71e950885ae913a05b390eccef925e342acceaeb0` |
| 2026-11-19 | `761a01654ee462ba5679d2de39a8b6d00b72d8824396affbf161e35acc738d47` |
| 2026-11-20 | `69162047cef12e4cb27b420bdd2300c3c2489002c2f1f196a9e3026559d7f74b` |
| 2026-11-23 | `29b9fd401dd3e6377032d435072b49957540e2077e9fdab75f8fe693349109e1` |

**PULL / REPRICE counts — book-integrity-v2 (`036668624432…`) vs v7 (`5ea6cc7012bd…`)**

| date | v2 PULL | v2 REPRICE | v7 PULL | v7 REPRICE |
|------|--------:|-----------:|--------:|-----------:|
| 2026-11-16 | 1 | 0 | 15 | 12 |
| 2026-11-17 | 1 | 0 | 13 | 13 |
| 2026-11-18 | 2 | 0 | 15 | 11 |
| 2026-11-19 | 0 | 0 | 13 | 8 |
| 2026-11-20 | 3 | 0 | 19 | 10 |
| 2026-11-23 | 4 | 0 | 13 | 20 |

STALE_BOOK v5→v7 drop = MULTI confirm-window restores removed (`multi_pull_enabled=false` + v6/v7 age/LEVEL_SHIFT). See re-lock report.

### Module A re-lock v4 (approved Nam 2026-11-25)

`MODULE_LOGIC_VERSION["A"]` → `foreign-flow-v4`. Engine `config_hash` → `01676cf362e2…` (was `5ea6cc7012bd…`).

**Changelog A v1→v4:** (1) §A6 dominance — labelled side = dominant CUSUM leg; (2) generic `ACCUMULATION`/`DISTRIBUTION` classes + `absorption` flag; (3) §A10 hysteresis — emit only after candidate **direction** holds ≥ `alert_min_hold_bars` (default 3); subclass = latest bar; cooldown per direction; flip needs opposite CUSUM > h and dominate for hold bars.

**Verified:** bars + Module B `book_events_alerts_hash` equal prior lock (`5ea6cc70…`) via `ops.stage_run` (config id remapped); order **42** `tca_hash` `47962656…` restored (forecast band `[0,0]` as locked); order **43** `tca_hash` `3c932304…` first lock; DQ ERROR 16..25 = 0.

**Alert counts (classification + FLOW_SPIKE) — v1 / v3 / v4**

| date | v1 (`fccb592c…`) | v3 (`5ea6cc70…`) | v4 (`01676cf3…`) |
|------|-----------------:|-----------------:|-----------------:|
| 2026-11-16 | 360 | 818 | 148 |
| 2026-11-17 | — | 819 | 162 |
| 2026-11-18 | — | 829 | 144 |
| 2026-11-19 | — | 948 | 175 |
| 2026-11-20 | — | 870 | 169 |
| 2026-11-23 | — | 814 | 192 |
| 2026-11-25 | — | 722 | 117 |

Day-16 by class (v1 → v3 → v4): STEALTH_ACC 144→331→35; STEALTH_DIST 132→288→23; AGG_ACC 30→33→18; AGG_DIST 40→44→19; ACCUM 0→56→22; DIST 0→52→17; FLOW_SPIKE 14→14→14. v4/v1 day-16 = 0.41 (< 1.2×).

### Module A re-lock v5 (A15; accepted retroactively Nam 2026-11-26)

`MODULE_LOGIC_VERSION["A"]` → `foreign-flow-v5`. Engine `config_hash` unchanged (`01676cf362e2…`).

**Changelog v5 (A15): per-side CUSUM run** — labelled-side window = last bar that side's S was 0 → alert bar; opposite leg leaving 0 must not reset the labelled run. Affects `window_min` / `window_dnfv_vnd` / subclass labels (e.g. MSN 19/11 14:23 AGGRESSIVE_DIST → DIST) and `metrics_alerts_hash`; bars + Module B unchanged.

**Alert counts (classification + FLOW_SPIKE) — v4 vs v5**

| date | v4 | v5 | Δ |
|------|---:|---:|--:|
| 2026-11-16 | 148 | 141 | −7 |
| 2026-11-17 | 162 | 146 | −16 |
| 2026-11-18 | 144 | 132 | −12 |
| 2026-11-19 | 175 | 164 | −11 |
| 2026-11-20 | 169 | 161 | −8 |
| 2026-11-23 | 192 | 176 | −16 |
| 2026-11-25 | 117 | 111 | −6 |

## Stage targets

| stage | target |
|-------|--------|
| engine full day | < 60 s (cache-hit path ~2 min OK for day-19) |
| ingest | aspirational &lt; 60 s; **accepted new-day cycle ≈ 8 min** (perf push stopped 2026-11-19) |
| batch_eval n=300 two days | < 2 min |
| cycle nothing dirty | < 5 s |

## Notes

- Bronze ~545–603 MB/day; ~1.3–1.5M frames. Decode+merge dominates wall time.
- `--profile` added for bronze_read / decode / accept / bars / A / B / sim / db_write + peak RSS.
- Ingest `db_write` 562 s → ~92 s after deduped `ensure_instrument` (`ingest_db_write.md`); further decode/silver-churn work deferred.
- Raw JSON: `reports/perf/_hashes_before.json` (local only, not committed).
