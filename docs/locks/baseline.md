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

**Verified:** bars + Module B `book_events_alerts_hash` equal prior lock (`5ea6cc70…`) via `ops.stage_run` (config id remapped); order **42** `tca_hash` `47962656…` listed as matching (superseded 2026-11-26: that value is the sim-execution-v1 payload, see below); order **43** `tca_hash` `3c932304…` first lock; DQ ERROR 16..25 = 0.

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

## Hash scheme 2 + per-day input blocks (approved Nam 2026-11-26; re-locked 2026-11-27)

Investigation 2026-11-26 (lock drift 16–25/11): the v5 lock (`7c3ffd3`) mixed runs —
`bars_hash` / `book_events_alerts_hash` were carried over from config `5ea6cc70` while
`config_hash` moved to `01676cf3` (both hashes embed `config_hash` per row), and
`metrics_alerts_hash` came from an A-only run over reused bars that never read the NEO
stream (`room_asof = {}`). Engine output was deterministic (19/11 dry-run ×2 identical);
bronze re-sync and SSI daily-bar rewrite did not change any hash.

**`hash_scheme: 2`** (hashing change, not an output change — no `MODULE_LOGIC` bump).
`bars_hash` canonicalises values to what `analytics.bar` stores before hashing:
NUMERIC(·,2) columns (`last_px`, `mid_px`, `val`, `f_buy_val`, `f_sell_val`) → 2-dp string
(ROUND_HALF_UP), timestamps → UTC ISO, integral numbers → int, DOUBLE → `repr(float)`;
rows sorted by (symbol, bar_sec, bar_end UTC) inside `bars_hash`. Bars reused from the DB
and freshly built bars therefore hash identically (scheme 1: 19/11 reuse `878f9b7c…` vs
fresh `8460b175…` for the same bars). Metrics/alerts/book hashes are unchanged by scheme 2.
A lock without `hash_scheme` is scheme 1; `verify_locks` hard-fails on a scheme mismatch.

**Module A over reused bars** now streams NEO so foreign-room as-of values reach §A
`room_tight` (B/sim stay off unless requested).

**Per-day lock entry** (written only at an owner-approved re-lock; preview with
`scripts/verify_locks.py --candidate`, which prints and never writes):

```json
"2026-11-19": {
  "bars_hash": "sha256:…", "metrics_alerts_hash": "…", "book_events_alerts_hash": "…",
  "inputs": {"config_hash": "…", "bronze_neo_fp": "sha256:…",
             "adv_sigma_window_hash": "sha256:…", "ledger_state_hash": "sha256:…"},
  "provenance": {"run_id": "…", "bar_reuse": false, "modules": "A,B,bars,sim", "hash_scheme": 2}
}
```

`verify_locks` attributes each mismatch: `INPUTS_CHANGED[keys]` (inputs differ from the
lock), `LOGIC_DRIFT` (same inputs, different output → MODULE_LOGIC bump + owner approval),
`UNATTRIBUTED` (legacy entry without `inputs`). Config-hash mismatch is a hard FAIL.
Lock entries and verified runs must be full runs (no reused bars, no partial `--modules`).

### v5 re-lock 2026-11-27 (approved Nam 2026-11-27)

Written unchanged from `scripts/verify_locks.py --candidate` after a full cycle run
(run ids `REPLAY-<date>-7a46fab7abaa-01676cf362e2`; all modules, `bar_reuse=false`,
`hash_scheme=2`; every day's `inputs` + `provenance` recorded in the lock). Config
`01676cf3…` unchanged; `MODULE_LOGIC` A `foreign-flow-v5`, B `book-integrity-v7`,
sim **`sim-execution-v2`** (new key `MODULE_LOGIC_SIM`). 2026-11-26 added.

**Cause.** The previous v5 lock (`7c3ffd3`) mixed runs: `bars_hash` and
`book_events_alerts_hash` were carried over from config `5ea6cc70` (both hashes embed
`config_hash` per row) while `metrics_alerts_hash` came from an A-only run over reused bars
with no NEO stream (`room_asof = {}`). No single run could reproduce it.

**Proof bars/B content is unchanged.** Engine dry-run on current bronze + DB with the old
analytics config (`5ea6cc70`) and the scheme-1 bars hash reproduces the previous lock's
`bars_hash` **and** `book_events_alerts_hash` exactly on all 7 days (16–25/11). The
old→new change is the config label plus `hash_scheme` 2 only.

**Module A.** The previous A hash is reproduced exactly by the reuse path with
`room_asof = {}` (7/7 days). Against the new full run: alerts added 0, removed 0, severity
changed 0, **gained ROOM_TIGHT 0**; every alert's explanation now carries `ru`
(foreign-room utilisation). Highest `ru`: MBB 0.945 (threshold `room_tight` 0.95), TCB ≈ 0.92.

**TCA.** `tca_order_42` `47962656…` → `b6f2d6e1863e…` (sim-v2: forecast band
`[16.18, 30.35]` in the payload; fills identical); `tca_order_43` `3c93230424ff…` unchanged.

| date | bars (prev → new) | A (prev → new) | B (prev → new) | A alerts · PULL/REPRICE · bars |
|------|-------------------|----------------|----------------|--------------------------------|
| 2026-11-16 | `d8f32acf` → `80d8444c` | `5fd85247` → `68020cc5` | `b4df8c3d` → `f308e1f2` | 141 · 15/12 · 36 150 |
| 2026-11-17 | `b6fb92d5` → `a5c629d9` | `0f6181da` → `a54387ec` | `5aa65ff5` → `4496a6b9` | 146 · 13/13 · 36 150 |
| 2026-11-18 | `f7bfcde2` → `929da371` | `0cf14afe` → `19421a58` | `175e0771` → `d622e809` | 132 · 15/11 · 36 150 |
| 2026-11-19 | `aa05aa92` → `e5f7558c` | `7411839f` → `7c9904f9` | `761a0165` → `660471c0` | 164 · 13/8 · 36 150 |
| 2026-11-20 | `32a29448` → `34d4a387` | `fd131e49` → `6ebec83e` | `69162047` → `c1c2713f` | 161 · 19/10 · 37 350 |
| 2026-11-23 | `3912c22b` → `9fb392fa` | `e6922f60` → `8e17e493` | `29b9fd40` → `188d172b` | 176 · 13/20 · 36 150 |
| 2026-11-25 | `84a37f0f` → `40d5647a` | `7f99ba11` → `35fd3a0d` | `f7917247` → `1d7548f4` | 111 · 21/14 · 36 150 |
| 2026-11-26 | — → `3042e1b4` | — → `c52a6535` | — → `bd798c00` | 142 · 12/14 · 36 150 |

### Inputs-only update: 2026-11-23, 25, 26 (approved Nam 2026-11-28)

**Rule 90, input-only update approved by the owner without an `INPUTS_CHANGED` label.** The v5
outputs matched the lock, so `verify_locks` had no mismatch to attribute and printed no label.
It compares inputs only after a hash mismatch, so it had also passed while these three lock
entries held outdated inputs. The evidence for this update is the proof below. No output hash,
`MODULE_LOGIC_*` or `config_hash` changed.

**Written:** three `inputs.adv_sigma_window_hash` values and three `provenance.run_id` values
(`7a46fab7abaa` → `1ebfe31a690b`), taken from `verify_locks.py --candidate` after a v5 rerun
(`foreign-flow-v5`, HEAD `1ebfe31`, all modules, `bar_reuse=false`, `hash_scheme=2`).
`config_hash`, `bronze_neo_fp` and `ledger_state_hash` are unchanged on all three days.

| date | `adv_sigma_window_hash` (prev → new) |
|------|--------------------------------------|
| 2026-11-23 | `5f6b2a90` → `4ac8d751` |
| 2026-11-25 | `3b5f2d1a` → `6769c487` |
| 2026-11-26 | `abc2cd06` → `ae81086e` |

**What changed in the data:** only `ref.daily_bar.close_px` for FPT. The SSI fetch of
2026-11-27 rewrote these closes by a factor of 0.9775; `volume` and `value_vnd` are unchanged,
and no row was added to or removed from any window. For each day, the window rebuilt from SSI
bronze fetched before the previous lock was written hashes exactly to the previous input value.

| FPT session | close before (VND) | close now (VND) | in the window of |
|-------------|-------------------:|----------------:|------------------|
| 2026-11-20 | 45,000.00 | 43,987.50 | 23, 25, 26 |
| 2026-11-23 | 46,850.00 | 45,795.88 | 25, 26 |
| 2026-11-25 | 46,050.00 | 45,013.88 | 26 |

This is the mixed-basis FPT history: the full-history refetch has not been run, and it will
change these windows again. FPT `σ_d` is bit-identical on 23 and 25/11. On 26/11 it moved
from 0.015129 to 0.015281 without changing any output hash.

**Unchanged outputs:**

| date | bars | A | B |
|------|------|---|---|
| 2026-11-23 | `9fb392fa` | `8e17e493` | `188d172b` |
| 2026-11-25 | `40d5647a` | `35fd3a0d` | `1d7548f4` |
| 2026-11-26 | `3042e1b4` | `c52a6535` | `bd798c00` |

- The rerun's bars, A and B hashes equal the lock on all three days; `tca_order_42`
  (`b6f2d6e1`) and `tca_order_43` (`3c932304`) are equal too.
- All nine hashes also reproduce from the stored rows. For A and B this needs the values in
  the engine's own representation: timestamps in +07:00, book-event prices as floats, and
  metric `details` parsed from JSON text.
- Module A alerts (176, 111 and 142) and the 54 000 A metric rows of each day are identical,
  row for row, to a snapshot of the previous v5 results.
- Sim, portfolio and `ref.daily_bar` table checksums did not change during the rerun.

### A v6 + bars-v2 logic re-lock (approved Nam 2026-11-28)

**Versions bumped:** `MODULE_LOGIC_BARS` **`bars-v2`** (new lock key; the previous bars logic,
`bars-v1`, was not recorded in the lock) and `MODULE_LOGIC_A` `foreign-flow-v5` →
**`foreign-flow-v6`**. B `book-integrity-v7`, sim `sim-execution-v2`, config `01676cf3…` and
`hash_scheme` 2 are unchanged.

**Written from** `verify_locks.py --candidate` after a full engine cycle on HEAD `ef221fd`
(all modules, `bar_reuse=false`; the nine engine stages were marked dirty, ssi and ingest
stayed clean, nothing refetched). Bars, A, B, TCA and inputs are identical to the candidate
reviewed before the commits (run on `e747dc8` plus the same code). `verify_locks` attributes
every mismatch as `LOGIC_DRIFT`, on bars and A only; no `INPUTS_CHANGED`; every day's `inputs`
block equals the previous one.

New `provenance.run_id` values:
- `REPLAY-2026-11-16-ef221fdcc92e-01676cf362e2`
- `REPLAY-2026-11-17-ef221fdcc92e-01676cf362e2`
- `REPLAY-2026-11-18-ef221fdcc92e-01676cf362e2`
- `REPLAY-2026-11-19-ef221fdcc92e-01676cf362e2`
- `REPLAY-2026-11-20-ef221fdcc92e-01676cf362e2`
- `REPLAY-2026-11-23-ef221fdcc92e-01676cf362e2`
- `REPLAY-2026-11-25-ef221fdcc92e-01676cf362e2`
- `REPLAY-2026-11-26-ef221fdcc92e-01676cf362e2`

**What changed in logic**
- `bars-v2` (FORMULAS §0.4a): cumulative counters are monotone series, so a brief dip is not
  a reset and its recovery is not counted twice; each foreign side is booked on its own;
  lunch publications are booked in the first afternoon bar; a real reset needs ≥ 20
  consecutive low frames and ≥ 60 s. v1 had discarded 257 of 60 750 equity and 694 of 4 560
  futures 60 s bars over the nine sessions.
- `foreign-flow-v6`: foreign room and futures context are as of each bar (no whole-day
  values); the futures context counts one bar resolution (60 s). v6 alone, on v1 bars,
  added and removed no alert.

| date | bars (prev → new) | A (prev → new) | B |
|------|------|------|------|
| 2026-11-16 | `80d8444c` → `f606cc25` | `68020cc5` → `a52cb3c8` | `f308e1f2` same |
| 2026-11-17 | `a5c629d9` → `67a438dc` | `a54387ec` → `c592202c` | `4496a6b9` same |
| 2026-11-18 | `929da371` → `cbf8b573` | `19421a58` → `e261cac5` | `d622e809` same |
| 2026-11-19 | `e5f7558c` → `bcffba47` | `7c9904f9` → `4f9244df` | `660471c0` same |
| 2026-11-20 | `34d4a387` → `ed915130` | `6ebec83e` → `347b0bf0` | `c1c2713f` same |
| 2026-11-23 | `9fb392fa` → `59429275` | `8e17e493` → `028a9ce0` | `188d172b` same |
| 2026-11-25 | `40d5647a` → `94ba1f88` | `35fd3a0d` → `546afe1e` | `1d7548f4` same |
| 2026-11-26 | `3042e1b4` → `54064def` | `c52a6535` → `bfaea93e` | `bd798c00` same |
| 2026-11-27 | `a6466894` (not locked) | `1bcbf0d8` (not locked) | `c8b11e86` (not locked) |

TCA `tca_order_42` `b6f2d6e1…` and `tca_order_43` `3c932304…` unchanged. B hashes, B alerts,
metrics and book events, PULL/REPRICE and the sim tables are unchanged. A grid of 1 080
pretrade requests gave identical results (measured on the identical `e747dc8` candidate).

**Module A alerts per day** (27/11 is listed for completeness; it is not a locked day).
Shifted = same (symbol, type) with start 1–5 one-minute bars apart, matched one to one.
Causes come from replaying Module A on v1 bars plus each combination of causes; the replay
reproduces both versions exactly. R = restored discarded bar, S = foreign side no longer
held back by a NULL other side, L = lunch booking, mixed = more than one cause suffices
alone or only a combination does. The dip double count explains none (it changed no 60 s
bar).

| date | A alerts (v5 → v6 + bars-v2) | same start | shifted | removed | added | removed R/S/L/mixed | added R/S/L/mixed |
|------|------|------|------|------|------|------|------|
| 2026-11-16 | 141 → 137 | 119 | 5 | 17 | 13 | 10/2/2/3 | 6/4/3/0 |
| 2026-11-17 | 146 → 132 | 117 | 7 | 22 | 8 | 20/1/0/1 | 5/1/2/0 |
| 2026-11-18 | 132 → 133 | 101 | 6 | 25 | 26 | 19/0/3/3 | 7/15/4/0 |
| 2026-11-19 | 164 → 139 | 121 | 8 | 35 | 10 | 31/1/0/3 | 8/1/0/1 |
| 2026-11-20 | 161 → 156 | 131 | 7 | 23 | 18 | 21/2/0/0 | 9/7/1/1 |
| 2026-11-23 | 176 → 173 | 153 | 8 | 15 | 12 | 8/4/1/2 | 4/7/1/0 |
| 2026-11-25 | 111 → 94 | 76 | 6 | 29 | 12 | 21/6/0/2 | 8/4/0/0 |
| 2026-11-26 | 142 → 140 | 130 | 5 | 7 | 5 | 5/0/1/1 | 4/0/1/0 |
| 2026-11-27 | 147 → 139 | 124 | 5 | 18 | 10 | 16/1/1/0 | 5/1/3/1 |
| all 9 | 1320 → 1243 | 1072 | 57 | 191 | 114 | 151/17/8/15 | 56/40/15/3 |

**The 95-alert finding.** A bar discarded by v1 carried no flow and no quality flag, so
Module A read it as "no class": it ended the open alert and reset the 3-bar hold.
- **95** v1 classification alerts ended exactly on a discarded bar (in v2, 7 alerts end on
  those bars). After the 10-minute cooldown the same signal could open as new rows.
- Of the **191** truly removed alerts, **95** (a separate count that happens to match: 93 R,
  2 mixed) are pieces of one v2 alert that was open before the discarded bar and still open
  at the removed alert's start. Of the rest, 41 start while another same-direction v2 alert
  is open, 15 have another type in the same direction within 5 bars, 33 have no
  same-direction v2 alert and 7 are one-minute spikes.

**Bar-flow acceptance on raw data** (`tests/integration/test_bar_flow_acceptance.py`, slow,
run on `ef221fd`): for every symbol and session, Σ bar flows (volume, value, foreign buy and
sell quantity; 15 s and 60 s) equals the change of the exchange running totals over
continuous trading: **2,280 identities, 0 mismatches, 0 `CUM_RESET` bars**; VN30F
front month 2026-11-18 = **−3,142** contracts at both resolutions. This is not the full-day
total: ATO, ATC, put-through and post-close volume are in no bar. The real-reset rule never
fired on these sessions and is covered by synthetic tests only.

**One test expectation changed:** MSN 2026-11-19 14:25 labelled run 82 → 81 minutes
(restored bars and the lunch booking change the same-session baseline).

**Deferred, not part of this re-lock**
- **A v7, baselines (§A9 / §0.6):** the engine never passes prior-session `ΔNFV` or FShare
  samples to Module A, so every session uses the same-session expanding baseline (all 6 750
  A bars of 27/11 are `WARMUP_SAME_SESSION`). §A9 allows this only with fewer than 5 prior
  sessions. One early bar can therefore shift later `zA` for the rest of the day.
- **A v7, missing bar (§A10):** §A10 ends an alert on a missing bar; the code skips the
  alert lifecycle for flagged missing bars, so the alert stays open.
- **A v7, reopen rows:** a reopened signal can write a generic row and its escalation child
  within a minute, so alert row counts overstate separate signals.
- **pretrade-v2** (separate logic version): every caller passes an empty volume profile
  since the first pretrade commit (`f020e88`), so the schedule uses flat ADV20/225 even with
  ≥ 5 prior sessions, and the main paths start the schedule at the open instead of the
  `as_of` slot (§C5). Applying the formula literally is not enough: per-slot medians sum to
  a median 36 % of ADV20, which yields `MULTI_DAY` results shorter than one day. The formula
  needs a decision first. `LIMITATIONS.md` also states the flat profile is used only below
  5 prior sessions, which is not what the code does.

Local evidence, not part of the repository (`reports/` is never committed, project rule):
`reports/relock_v6_bars_v2/`.

## Lock rule: never restore or edit lock values by hand (Nam 2026-11-26)

Lock values (`docs/locks/hashes_lock.json`, and `exec.sim_order.tca` / any table a lock
reads) are **only** written from a verified **full** engine run: all modules, no reused
bars, `stage_run` ok, preview via `scripts/verify_locks.py --candidate`, owner approval.
Never "restore" a locked value by editing DB rows, payload fields or the lock file to make
a hash match. A hash that no longer reproduces is a finding (input change or logic change),
not something to patch.

Why: order 42 `tca_hash` `47962656…` was kept as "restored (forecast band `[0,0]`)" after
`0275973` had put the pretrade band into the TCA payload; no engine run since could produce
it. Today's payload with only `forecast_impact_bps=[0.0, 0.0]` hashes to exactly
`47962656…`; with the real band `[16.18, 30.35]` it is `b6f2d6e1…` (fills identical).

**`MODULE_LOGIC["sim"]` → `sim-execution-v2`** (forecast band inside the hashed TCA
payload). Finished sim results are now immutable per result key `{sim_logic, config_hash,
pretrade_result_hash, bronze_neo_fp}` stored in `tca.meta` (outside the hashed payload):
an identical REPLAY writes nothing; a different result under the same sim logic raises
`SIM_RESULT_DRIFT` (ops.dq_issue ERROR, engine exit 7) and writes nothing; only a sim
logic bump (or a legacy row without `meta`) rewrites. `verify_locks` checks `tca_order_*`
and `MODULE_LOGIC_SIM`. The TCA payload is pinned per sim logic version in
`tests/unit/execution/test_tca_payload_guard.py`.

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

### Inputs-only re-lock: FPT full-history rebase; 27/11 and 30/11 added (approved Nam 2026-12-01)

**Rule 90, input change only: no `MODULE_LOGIC_*` bump.** `MODULE_LOGIC` bars `bars-v2`,
A `foreign-flow-v6`, B `book-integrity-v7`, sim `sim-execution-v2`, config `01676cf3…` and
`hash_scheme` 2 are unchanged. No engine code, config or dependency file differs between the
previous lock's code (`ef221fd`) and this run's (`fc27e12`).

**Written from** `verify_locks.py --candidate` after engine runs of all ten days on `fc27e12`
(all modules, `bar_reuse=false`, `hash_scheme` 2). 30/11 ran first (ssi, ingest, engine); its
ingest applied the new FPT rows and marked the nine earlier engine stages dirty; a second
cycle (16/11 → 30/11) re-ran them. ssi and ingest of the earlier days stayed clean.
`run_id` = `REPLAY-<date>-fc27e124be75-01676cf362e2`.

**Attribution.** On the previous lock, `verify_locks` reports four mismatches, all
`metrics_alerts_hash` `INPUTS_CHANGED[adv_sigma_window_hash]` (17, 19, 20, 25/11); no
`LOGIC_DRIFT`, no `UNATTRIBUTED`; `tca_order_42` / `tca_order_43` match. The same input key
also changed on 16, 18, 23 and 26/11, where no output hash moved (`verify_locks` compares
inputs only after a hash mismatch; found by comparing the candidate's `inputs` blocks).
`bronze_neo_fp`, `ledger_state_hash` and `config_hash` are unchanged on all eight days.

**Note: input drift under unchanged outputs.** `adv_sigma_window_hash` changed on **all 8
locked days**, but `verify_locks` only reported 17, 19, 20 and 25/11, because it checks inputs
only when an output hash differs (BACKLOG #10).

**What changed in the data.** `ssi_backfill --full-history FPT`, 2026-11-30 19:54 (marker
`begin`/`commit`, conn `f5ce8365db6b`, 282 rows, reason `forced`;
`CORPORATE_ACTION_REBASE` status `applied`). 271 closes (13–23/10/2025 and
31/10/2025–19/11/2026) are multiplied by 0.9775; the ten rows already on that basis
(24–30/10/2025, 20–27/11/2026) are unchanged; `volume` and `value_vnd` are unchanged on every
existing row; 30/11 is new. Against SSI `price_change_percent` the series had three breaks
(23→24/10/2025, 30→31/10/2025, 19→20/11/2026; largest gap 2.30 %) and now has none (largest
0.027 %, limit 0.30 %). 19→20/11: −3.75 % from closes before, −1.53 % now, equal to the
official return (not checked against a source outside SSI). The other 31 symbols are
unchanged in accepted bronze and in `ref.daily_bar`.

| date | `adv_sigma_window_hash` (prev → new) | A (prev → new) | bars | B |
|------|------|------|------|------|
| 2026-11-16 | `6b13b7bc` → `ad3ca20e` | `a52cb3c8` same | `f606cc25` same | `f308e1f2` same |
| 2026-11-17 | `b5c4867e` → `948c032a` | `c592202c` → `99f8fbe2` | `67a438dc` same | `4496a6b9` same |
| 2026-11-18 | `69edeb49` → `d7b83b0d` | `e261cac5` same | `cbf8b573` same | `d622e809` same |
| 2026-11-19 | `f95ceea6` → `df5d1754` | `4f9244df` → `d5064145` | `bcffba47` same | `660471c0` same |
| 2026-11-20 | `18287838` → `9ef79805` | `347b0bf0` → `49934a44` | `ed915130` same | `c1c2713f` same |
| 2026-11-23 | `4ac8d751` → `256a472b` | `028a9ce0` same | `59429275` same | `188d172b` same |
| 2026-11-25 | `6769c487` → `306c4592` | `546afe1e` → `2a16612b` | `94ba1f88` same | `1d7548f4` same |
| 2026-11-26 | `ae81086e` → `5a5e3ce1` | `bfaea93e` same | `54064def` same | `bd798c00` same |

**Output diff, row for row** (bars, metrics, alerts, book events; run-scoped ids and creation
times ignored). No row was added or removed on any previously run day. Only FPT rows changed:
`A.sigma_run` values, the same value in alert explanations (`c_sigma_run`), and one flag on
27/11. No alert changed type, severity, start or end. Bars and book events are identical.

| date | `A.sigma_run` rows changed | FPT bars on `SIGMA_FROM_DAILY` | FPT σ_d relative change | alerts with changed explanation | largest `sigma_run` change |
|------|----:|----:|----:|----:|----:|
| 2026-11-16 | 0 | 166 | 0 (bit-identical) | 0 | — |
| 2026-11-17 | 192 | 192 | −1.4e-06 | 5 | 1.7e-08 |
| 2026-11-18 | 0 | 106 | 0 (bit-identical) | 0 | — |
| 2026-11-19 | 26 | 26 | −5.2e-06 | 0 | 5.9e-08 |
| 2026-11-20 | 27 | 27 | −5.1e-06 | 1 | 2.5e-08 |
| 2026-11-23 | 0 | 0 | −7.9e-06 | 0 | — |
| 2026-11-25 | 121 | 121 | −7.9e-06 | 5 | 6.0e-08 |
| 2026-11-26 | 0 | 0 | −1.0 % | 0 | — |
| 2026-11-27 (not locked before) | 98 | 98 | −3.1 % | 2 | 2.1e-04 |

Changed rows equal the FPT bars that use the daily-σ fallback, except where σ_d is
bit-identical. On 17–25/11 the relative changes are of order 1e-6, consistent with rounding
the rescaled closes to two decimals.

**The one flag change:** FPT `ACCUMULATION` starting 27/11 10:36 (+07:00): `absorption`
`false` → `true` (FORMULAS §A6: `r_run < −c·sigma_run`). `r_run` −0.005568 is unchanged;
`c_sigma_run` moved 0.005606 → 0.005429 (`stealth_c` 1.0).

**New days.** 2026-11-27 was run on 28/11 (`ef221fd`, mixed-basis FPT) but never locked:
bars `a6466894` and B `c8b11e86` are identical to that run, A `1bcbf0d8` → `5513cbf6`
(the rows above). 2026-11-30 is a first run; there is nothing to compare it with.

| date | bars | A | B |
|------|------|---|---|
| 2026-11-27 | `a6466894` | `5513cbf6` | `c8b11e86` |
| 2026-11-30 | `94492adc` | `1971fe78` | `130941cc` |

PULL/REPRICE for the new days (the layout `verify_locks.py` reads):

| date | alerts | bars | PULL | REPRICE |
|------|------|------|------|------|
| 2026-11-27 | 140 | 36150 | 15 | 8 |
| 2026-11-30 | 155 | 36150 | 13 | 12 |

27/11 has 139 A alerts and 1 `LIQUIDITY_TRAP`; 30/11 has 155 A alerts and no B alert. All
alerts are `INFO`.

**Other state.** `tca_order_42` `b6f2d6e1…` and `tca_order_43` `3c932304…`, `exec.sim_order`,
`exec.sim_fill`, `risk.portfolio` and `risk.position` are unchanged. `risk.portfolio_snapshot`
gained 265 rows for 30/11; its earlier rows are identical. `ref.daily_bar` changed in FPT
rows only.

Local evidence, not part of the repository: `reports/relock_fpt_rebase_2026-12-01/`.
