# Undercurrent (Mạch Ngầm) Architecture

[🇻🇳 Tiếng Việt](ARCHITECTURE.md) · 🇬🇧 English

Read alongside: [`FINANCE_LOGIC.en.md`](FINANCE_LOGIC.en.md) (financial logic) · [`FORMULAS.md`](FORMULAS.md) (exact formulas) · [`schema.sql`](schema.sql) (database) · [`LIMITATIONS.en.md`](LIMITATIONS.en.md) (limitations) · [`DEPLOY.md`](DEPLOY.md) (deployment).

**One-paragraph summary.** Undercurrent collects raw market data from VPBankS NEO (primary) and SSI (supplementary), stores it verbatim as evidence, normalises it and checks quality, builds time bars, and then computes three groups of answers: foreign money flow (A), order-book reliability (B), and the cost and limits of a large order (C). All computation is *deterministic*: the same input gives the same output, locked by hashes. The system never places a real order.

---

## Contents

1. [Positioning, users, scope](#1-positioning-users-scope)
2. [Design principles](#2-design-principles)
3. [System context](#3-system-context)
4. [Layers and responsibilities](#4-layers-and-responsibilities)
5. [Data flow, end to end](#5-data-flow-end-to-end)
6. [Time, replay and determinism](#6-time-replay-and-determinism)
7. [Data model](#7-data-model)
8. [Data quality](#8-data-quality)
9. [The three analytics modules](#9-the-three-analytics-modules)
10. [Simulated execution, TCA, portfolio](#10-simulated-execution-tca-portfolio)
11. [Locking results with hashes](#11-locking-results-with-hashes)
12. [API and the public read-only mode](#12-api-and-the-public-read-only-mode)
13. [Deployment](#13-deployment)
14. [Quality attributes and resource budgets](#14-quality-attributes-and-resource-budgets)
15. [Common failures and how the system reacts](#15-common-failures-and-how-the-system-reacts)
16. [Source code map](#16-source-code-map)
17. [Design decisions (ADRs)](#17-design-decisions-adrs)

---

## 1. Positioning, users, scope

> A price board lets you **see the price**. Undercurrent lets you see **what runs beneath the price**: foreign money quietly accumulating, phantom liquidity in the order book, and what a large order will cost before you place it.

This is an academic analysis tool, not investment advice. The system places no real orders and does not forecast prices.

| | |
|---|---|
| **Problem** | Price boards mostly show price and volume. Users must infer for themselves: is net foreign buying real accumulation or noise? Is a thick 3-level book real liquidity? How much will a 10 bn VND order slip, and does it breach a limit? |
| **Primary users** | Analysts or traders at small funds, brokers serving institutions, large individual investors (roughly 1 to 10 bn VND per order and up). |
| **Secondary users** | Risk managers (limits, concentration, days-to-liquidate); microstructure researchers. |
| **Value** | Three answers with numbers, explanations, and the means to verify them. |

| Group | Content |
|---|---|
| **Core** | **A. Foreign Flow Radar** · **B. Book Integrity** · **C. Pre-trade Impact & Limit Gate** |
| **Supporting** | Data-quality checks; simulated execution and TCA; simulated portfolio (NAV, weights, HHI, days-to-liquidate, stress); connection status and data freshness |
| **Extension** | VN30F1M basis against VN30 |
| **Not yet** | NEO vs SSI reconciliation running automatically inside the engine (the schema has a `RECON_MISMATCH` type; reconciliation currently runs through `scripts/recon_neo_ssi.py`) |
| **Out of scope** | VPIN, intraday GARCH, ML anomaly detection, multi-user login, Redis, Kafka, real orders |

---

## 2. Design principles

Each principle comes with the *mechanism* that enforces it, not just an aspiration.

| # | Principle | Enforcing mechanism |
|---|---|---|
| P1 | **Read-only, no real orders** | No order client in the source; `tests/test_no_trading.py` scans `src/` for NEO trading paths. Simulated orders live separately in `exec.sim_order` with `is_simulated = TRUE`. |
| P2 | **NEO is the only source for in-session numbers** | SSI supplies only daily history, reference data and reconciliation. If NEO is missing the UI shows "no data"; it never silently substitutes SSI. |
| P3 | **Deterministic** | The engine reads only the event clock; a test checks both source kinds agree; results are locked by hashes. |
| P4 | **No look-ahead** | A value at time t uses only data with `exchange_ts ≤ t`; baselines use prior sessions only. |
| P5 | **Unambiguous units and time** | Prices in whole VND, quantities in shares; unit conversion only in mappers. `timestamptz` storage; `session_date` and display in `Asia/Ho_Chi_Minh`. |
| P6 | **Missing data says missing** | Formulas return `None` with a quality flag, never 0 and never divide by ε. |
| P7 | **Thresholds are configuration, not code** | Every threshold lives in `configs/*.yaml`; each function cites its `FORMULAS.md` section. |
| P8 | **Always explainable** | Every alert and pre-trade check states value, threshold, source and time. |
| P9 | **Bounded memory** | One session of data is processed as a stream (batches ≤ 100,000 rows); peak RSS target 1.5 GB per process. |

---

## 3. System context

```text
                    ┌────────────────────┐   ┌────────────────────┐
                    │ VPBankS NEO (main) │   │   SSI FastConnect  │
                    │ WebSocket + REST   │   │ REST (supplement)  │
                    └─────────┬──────────┘   └─────────┬──────────┘
                              │ real time              │ daily history, reference
                              ▼                        ▼
                    ┌─────────────────────────────────────────────┐
                    │            UNDERCURRENT (this system)        │
                    │ collect → bronze → normalise/DQ → bars →     │
                    │ analytics A/B/C → database → API → web       │
                    └──────────────┬──────────────────────────────┘
                                   │ read-only
                                   ▼
                    Users (analysts, traders, risk managers)

   No path exists from this system to: order placement, accounts, NEO assets.
```

Two things to remember:

- **Only two data sources reach outside**, and both are *read-only*.
- **Users never touch provider credentials.** The public build runs a single API process that holds none.

---

## 4. Layers and responsibilities

```text
 L7  UI             web/                    displays; computes no financial figures
 L6  API            api/                    serves data; computes pre-trade on request
 L5  Storage        store/ + Postgres       bars, metrics, alerts, simulated orders
 L4  Analytics      analytics/ execution/ risk/
 L3  Bars, baseline bars/                   turns an irregular stream into an even time grid
 L2  Normalise, DQ  normalize/ dq/          units, timezone, duplicates, ordering, error flags
 L1  Bronze         bronze/                 raw messages, append-only
 L0  Collection     collector/ providers/   NEO WS/REST, SSI REST
```

### L0 Collection (`collector/`, `providers/`)

- Receives NEO messages over WebSocket (binary Avro, not JSON) and REST; receives daily history from SSI.
- Auto-reconnects; re-logs in before the token expires; treats silence beyond `stream_stale_sec` during continuous trading as a lost stream and forces a reconnect.
- Rate-limits with a shared limiter, default 4 requests/s (NEO allows 5).
- Prefers WebSocket over polling.
- Runs continuously on an EC2 instance with a fixed IP registered with NEO; separate from the engine because **lost data cannot be re-collected**, whereas the engine can be fixed and re-run later.

### L1 Bronze (`bronze/`)

- zstd-compressed JSONL files at `bronze/<date>/<NEO|SSI>/<topic>-<hour>.jsonl.zst`.
- Append-only, with a local sequence number and `_conn` connection events (drop/restore).
- It is the **evidence** and the **replay source**. Raw messages are not stored in Postgres: files are cheaper, easy to slice, and easy to package as a small sample.

### L2 Normalise and DQ (`normalize/`, `dq/`, `store/`)

- Decodes and maps provider fields to the canonical model; converts units to whole VND and shares.
- Drops exact duplicates (`DUPLICATE_SUPPRESSED`), stale frames whose volume went backwards (`STALE_REGRESS`), crossed/locked books (`CROSSED_OR_LOCKED_BOOK`), off-tick prices (`OFF_TICK`), and A→B→A flickering books (`STALE_BOOK`).
- Records problems in `ops.dq_issue`; writes "accepted" snapshots to the database.

### L3 Bars and baselines (`bars/`)

- Aggregates the irregular stream into **15-second** and **1-minute** bars aligned to the local clock, only during continuous phases.
- Builds *time-of-day baselines*: the value for the same minute over the previous N sessions (see [`FINANCE_LOGIC.en.md`](FINANCE_LOGIC.en.md)).
- Cumulative counters are made monotone before differencing (`bars-v2`).

### L4 Analytics (`analytics/`, `execution/`, `risk/`)

- Modules A, B, basis; module C; simulated fills; TCA; portfolio risk.
- Pure functions for statistics (`analytics/stats.py`): median, MAD, robust z, percentile, CUSUM.
- Every threshold is read from `configs/`.

### L5 Storage (`store/`, PostgreSQL 16 + TimescaleDB)

Eight schemas: `ref`, `mkt`, `flow`, `deriv`, `analytics`, `exec`, `risk`, `ops` (see [section 7](#7-data-model)).

### L6 API (`api/`)

FastAPI, prefix `/v1`. See [section 12](#12-api-and-the-public-read-only-mode).

### L7 UI (`web/`)

React 19, Vite, TypeScript, ECharts, AG Grid, TanStack Query. Displays through REST and polling (no WebSocket to the browser). It computes no financial figures. UI strings live in `vi.json` / `en.json` catalogues with identical keys.

---

## 5. Data flow, end to end

### 5.1 Main flow

```text
        EC2 (Elastic IP registered with NEO)
  NEO WebSocket + REST ──► collector ──► bronze/<date>/NEO/<topic>-<hour>.jsonl.zst
                                             │
                                             │ copied to dev machine, byte counts verified
                                             ▼
        Dev machine
  SSI REST ──► ssi_backfill ──► bronze/<date>/SSI/…
                                             │
                            cycle:  ssi ─► ingest ─► engine   (re-runs only when inputs change)
                                             │
                    ingest: decode, normalise, quality checks, write snapshots
                    engine: event clock ─► 15 s and 1 min bars ─► A, B ─► alerts
                                                                   └─► simulated fills, TCA
                                             │
                                             ▼
                    PostgreSQL 16 + TimescaleDB  ──►  FastAPI /v1  ──►  Web
                    (ref, mkt, flow, deriv,           (C computed on   (React, Vite,
                     analytics, exec, risk, ops)       request)         REST + polling)
```

The engine processes each stored session (`REPLAY`). The code has two event sources, `ReplaySource` and `LiveSource` (tails bronze files on the same machine), with a test that the two agree; the engine CLI currently reads through the bronze reader or an event cache and is not yet wired to `LiveSource`.

### 5.2 Life of a message

| Step | What happens | On failure |
|---|---|---|
| 1 | The collector receives the message, stamps `recv_ts`, writes it to bronze | Disconnect → write a `_conn` event, auto-reconnect |
| 2 | Ingest decodes and maps to the canonical model | Corrupt message → `MALFORMED`, skipped and logged |
| 3 | DQ drops duplicates, stale frames, nonsensical books | Records a `dq_issue`; the message does not enter the "accepted" stream |
| 4 | The engine reads in order and advances the event clock | Data gap → the bar is flagged `FEED_GAP`/`NO_DATA`, no number is made up |
| 5 | Build bars, compute A and B, simulate fills | Baseline too thin → `None` + flag; alert downgraded or suppressed |
| 6 | Write bars, metrics, alerts, with `run_id` and `config_hash` | Re-writing a session replaces the whole partition (idempotent) |
| 7 | The API reads; the web shows the same quality flags | Missing data → "No data for this session", never shown as 0 |

---

## 6. Time, replay and determinism

**Event clock.** The engine never calls `datetime.now()`. Time advances only with the message's `exchange_ts`. Consequences:

- Replaying the same session twice gives the **same bytes** of results.
- It runs outside trading hours and on machines with no NEO connection.
- Replay pace is adjustable (`--speed 0` as fast as possible, `1` real time, `10` ten times).

**`Source` interface.** The engine knows one event-source interface with two implementations: `ReplaySource` (reads bronze) and `LiveSource` (tails). A test asserts both yield the same event sequence.

**Ordering.** Messages are ordered by event time and local sequence; database writes are idempotent (partitions replaced by `session_date` + `config_hash`/`run_id`).

**Timezone.** Absolute `timestamptz` storage; `session_date` and every display use `Asia/Ho_Chi_Minh` (GMT+7).

---

## 7. Data model

| Schema | Content | Main tables |
|---|---|---|
| `ref` | Reference data | `instrument`, `provider_symbol`, `trading_calendar`, `daily_bar` (daily history from SSI) |
| `mkt` | Market (snapshots) | `quote_snapshot` (3-level book, trades), `index_snapshot` |
| `flow` | Flows | `foreign_snapshot` (cumulative foreign volume) |
| `deriv` | Derivatives | `future_snapshot` (VN30F, open interest) |
| `analytics` | Analytics results | `bar`, `metric`, `alert`, `book_event` (PULL/SWEEP/REPRICE) |
| `exec` | Simulated orders | `sim_order`, `sim_fill` |
| `risk` | Simulated portfolio | `portfolio`, `position`, `portfolio_snapshot` |
| `ops` | Operations | `dq_issue`, `conn_event`, `recon_result`, `engine_state`, `audit_log`, `stage_run` |

Conventions: prices `NUMERIC(18,2)` VND, quantities `BIGINT`, money as `Decimal` in Python (avoids confusing thousands of VND with VND across the two sources). Column dictionary: [`DATA_DICTIONARY.md`](DATA_DICTIONARY.md). Schema: [`schema.sql`](schema.sql), managed by Alembic.

### Tracked universe

Per [`configs/universe.yaml`](../configs/universe.yaml): VN30 equities (membership taken from the provider, not hard-coded), the VNINDEX and VN30 indices, and the front-month VN30 future.

| Data | Source | Used for |
|---|---|---|
| 3-level book, trades | NEO (stream) | bars, B, C, simulation |
| Foreign (volume, value, room) | NEO | A |
| Indices, derivatives | NEO | context, basis |
| Daily history (price, volume, foreign) | SSI (REST) | ADV20, daily σ, stress |
| Portfolio | simulated (configured) | risk, pre-trade |

**SSI history gets rewritten** after corporate actions (splits, dividends): when detected, a symbol's whole history must be re-fetched and is applied only when complete and consistent (`CORPORATE_ACTION_REBASE`).

---

## 8. Data quality

DQ is not a side step; it is a *layer* whose results are shown to users. Some key flags:

| Flag / issue type | Meaning | Effect |
|---|---|---|
| `DUPLICATE_SUPPRESSED` | Exact duplicate message | Dropped, counted |
| `STALE_REGRESS` | Cumulative volume went backwards (old replica) | Excluded from the accepted stream |
| `STALE_BOOK` | Book flicker A→B→A within 1 s | Excluded from B computations |
| `CROSSED_OR_LOCKED_BOOK`, `OFF_TICK` | Crossed/locked book; off-tick price | Interval skipped |
| `CUM_RESET` | A cumulative counter truly reset | The bar gets no flow |
| `FEED_GAP`, `NO_DATA` | Stream silent for too long | No number for that bar |
| `FOREIGN_SEED_LATE` | First foreign value appeared late | Recorded, not booked |
| `CORPORATE_ACTION_REBASE` | SSI rewrote price history | Whole history re-fetched before applying |

A symbol silent for 20 to 40 seconds while the feed is healthy is **normal** (NEO publishes on change); so pre-trade treats data as stale only when *the whole feed* is silent, on a disconnect, or when the symbol is silent for over 30 minutes during continuous trading.

---

## 9. The three analytics modules

The plain-language explanation with examples: [`FINANCE_LOGIC.en.md`](FINANCE_LOGIC.en.md). The exact specification: [`FORMULAS.md`](FORMULAS.md). This section only summarises the *flow*.

### A. Foreign Flow Radar

```text
NEO cumulative counters → monotone series → ΔNFV per 1-min bar
 → robust z against baseline → CUSUM (S⁺, S⁻) → dominant? → did price react?
 → classification → 3-bar hysteresis → alert + explanation
```

*Current state:* the specification allows comparing with the same time of day on prior sessions; the engine does not yet pass prior-session samples to module A, so the baseline is an expanding window **within the same session** (flag `WARMUP_SAME_SESSION`).

### B. Book Integrity

```text
2 consecutive snapshots → valid? → allocate traded volume to a virtual book
 → remaining drop = cancel → large wall? → REPRICE or PULL? → confirm on the next snapshot
 → ≥ 2 PULLs + abnormal cancel ratio within 5 minutes → LIQUIDITY_TRAP
```

3-level data does not show individual orders; this is an indication, not proof of manipulation.

### C. Pre-trade Impact & Limit Gate

```text
symbol + side + notional → latest accepted book ≤ as_of → Q (100-share lot)
 → walk 3 levels → square-root impact [lo, hi] → schedule from ρ
 → 12 limit checks → PASS/WARN/REJECT (worst) → book-integrity context
```

*Current state:* the schedule uses a flat ADV20/225 volume profile while fewer than 5 prior sessions exist.

### Basis (extension)

`F − I` between VN30F1M and VN30, annualised carry, percentile by position in the contract's life; `BASIS_EXTREME` alert.

---

## 10. Simulated execution, TCA, portfolio

- **Simulation:** *taker* orders, continuous phases only, at most ρ × market volume per interval, walking a shared virtual book, with a phantom-liquidity guard (`PHANTOM_REFUSED`). A user order becomes WORKING only if the limit gate returns PASS or WARN.
- **Cash/share reserves:** a buy reserves `Q × P̂_hi × (1 + fee)` up front; a sell reserves settled shares; bought shares become sellable after T+2.
- **TCA:** splits cost into decision delay, arrival slippage, fees and opportunity cost; compared with the forecast by MAE, bias and interval coverage. Replay is *open-loop*, so TCA is biased low (see [`LIMITATIONS.en.md`](LIMITATIONS.en.md)).
- **Portfolio:** NAV, weights, HHI, Top-K, days-to-liquidate, market stress (β from SSI history) and liquidity stress (spread ×2).

---

## 11. Locking results with hashes

Goal: **prove a number did not change**, or if it did, know *why*.

`docs/locks/hashes_lock.json` records, for each locked day:

| Component | Content |
|---|---|
| Output hashes | bars; module A metrics and alerts; module B book events, metrics and alerts |
| `inputs` | `config_hash`, NEO bronze fingerprint, ADV20/σ windows from SSI history, simulated-ledger state |
| `provenance` | `run_id`, whether bars were reused, which modules ran, `hash_scheme` |
| Global | per-module logic versions (`MODULE_LOGIC_*`), TCA hashes of the locked simulated orders |

`scripts/verify_locks.py` re-runs and classifies each mismatch:

| Label | Meaning | Handling |
|---|---|---|
| `INPUTS_CHANGED[...]` | Inputs changed | Re-lock with the new `inputs`; **no** logic-version bump |
| `LOGIC_DRIFT` | Same inputs, different output | Bump the module's logic version |
| `UNATTRIBUTED` | The lock entry has no `inputs` to attribute a cause | Treated as a logic change |

Rules: a logic change bumps the module version; every re-lock needs a per-day diff report and the project owner's approval; lock values are never edited by hand; a logic change and a data change are never mixed in one re-lock; only a full run (all modules, no bar reuse) may be locked. History: [`locks/baseline.md`](locks/baseline.md).

*Current limit:* the tool compares `inputs` only after an output hash mismatches, so an input change that leaves outputs identical is not reported ([`BACKLOG.md`](BACKLOG.md), item 10).

The engine `config_hash` hashes `analytics.yaml` and `market_rules.yaml` **without** the holiday list, so adding a future holiday does not invalidate locked sessions.

---

## 12. API and the public read-only mode

The API is FastAPI, prefix `/v1`. Route groups: sessions and calendar (`/sessions`, `/calendar`, `/context`), market (`/market/...`), foreign flow (`/foreign/...`), order book (`/book/...`, events, terrain, timeline), pre-trade (`/pretrade`, `/pretrade/context`, cost curve and surface), simulated orders and portfolio (`/sim/orders`, `/portfolio...`), risk (`/risk/overview`), data quality (`/dq/{date}`), batch evaluation, and status (`/health`, `/mode`).

### `PUBLIC_READONLY` mode

| Layer | Behaviour |
|---|---|
| Methods | Every write method returns 403 before routing. The only exception: `POST /v1/pretrade` (computation only, body ≤ 16 KB). |
| Routes | Only routes on the allowlist are served; any other returns 404, including Ops routes, `/docs`, `/openapi.json`. |
| Load | Per-IP limits: reads 600/min, computes 30/min; one compute at a time; concurrent reads kept below the database pool size. |
| Cache | Only successful GET responses with data, for a locked day before today, are cached (with an `ETag`); everything else is `no-store`. |
| Startup | The API refuses to run if the environment holds provider credentials or CORS is `*`. |
| Web | Hides the Ops workspace and the simulated-order button. |

Per-endpoint audit: [`PUBLIC_API_AUDIT.md`](PUBLIC_API_AUDIT.md).

In local mode, cancelling a simulated order needs the `UC_API_KEY` key; the Vite dev proxy injects it into the header for `/v1`. Never place the key in a `VITE_*` variable (it would be bundled into code that runs in the browser).

---

## 13. Deployment

### 13.1 Locally

`docker compose up -d db` (Postgres + TimescaleDB), the engine in `REPLAY`, `make api`, `npm run dev` in `web/`.

### 13.2 The public build

```text
browser ── Vercel (static web)
    └── HTTPS ── Cloudflare ══ Tunnel (EC2 connects outward) ══ cloudflared
                                                                    │ 127.0.0.1:8000
       EC2: NEO collector (resource priority)              FastAPI, PUBLIC_READONLY=true
                                                                    │ 127.0.0.1:5432
                                                        Postgres + TimescaleDB (Docker)
                                                                    ▲
       dev machine: verify_locks passes ─► dump locked days ─► restore into a fresh database
```

- The engine does **not** run on EC2. The public database is a dump from the dev machine, holding only the days in the lock file and a slice of operational data on an allowlist (run status, scrubbed DQ issues, run identifiers).
- Apart from SSH from one fixed address, EC2 opens no inbound port; the API and database listen only on `127.0.0.1`. The Cloudflare Tunnel is initiated from EC2; the machine's public IP is in no DNS record or published file.
- After every re-lock, the public database and the lock file must be updated together.
- Procedure and resource budgets: [`DEPLOY.md`](DEPLOY.md).

---

## 14. Quality attributes and resource budgets

| Attribute | How it is achieved | Evidence |
|---|---|---|
| **Reproducibility** | Event clock, closed sources, idempotent writes | Per-day lock hashes; `verify_locks` |
| **Safety** | No order client; the API imports no provider client; the public build holds no credentials | `tests/test_no_trading.py`, API import-closure test |
| **Correctness** | Hand-computed formula fixtures; property invariants | `tests/unit`, `tests/property` |
| **Resilience** | Auto-reconnect, token refresh, silent-stream watchdog | `tests/faults` |
| **Performance** | Streamed processing in batches ≤ 100,000 rows; one engine session takes a few hundred seconds | Measured in the performance reports |
| **Memory** | Peak RSS target 1.5 GB per process; heavy commands run through `scripts/heavy.sh` | Memory regression test |
| **Public load** | Rate limits, one compute at a time, locked-day caching | `PUBLIC_API_AUDIT.md` |

EC2 resource budgets (disk, RAM, swap) are in [`DEPLOY.md`](DEPLOY.md) section 1.

---

## 15. Common failures and how the system reacts

| Incident | What the system does | What the user sees |
|---|---|---|
| NEO connection lost | Writes `_conn`, auto-reconnects; silence beyond `2 × stream_stale_sec` forces a reconnect | The bar is flagged `FEED_GAP`; pre-trade reports `STALE_BOOK_ASOF` |
| Token expires | Logs in again before expiry (plan: 15 minutes ahead; NEO has no refresh endpoint) | Nothing |
| Duplicate or out-of-order messages | DQ drops and counts them | DQ figures on the Data quality screen |
| Cumulative counter goes backwards | Monotone series; a real reset only when below for long enough (≥ 20 frames and ≥ 60 s) | No spurious negative flow |
| SSI rewrites history | Re-fetches the whole symbol; does not apply until complete | The cycle stays "not clean" until the re-fetch finishes |
| No portfolio | Pre-trade still computes impact; portfolio-dependent checks REJECT (`PORTFOLIO_MISSING`) | A clear flag |
| ADV20 or daily σ missing | `DATA_MISSING` → the data check REJECTs | "No data" |
| Public build overloaded | 429 / 503 | A coded error message, no hang |

---

## 16. Source code map

| Directory (`src/undercurrent/`) | Job |
|---|---|
| `collector/`, `providers/` | NEO collection, SSI backfill, bronze writing; field and unit mapping |
| `normalize/`, `store/`, `dq/` | Canonical model, bronze reader, database writer, quality checks |
| `sources/`, `bars/`, `engine/`, `cycle/` | Event sources, bar building, module orchestration, incremental runs |
| `market_rules/` | Tick size, lot, price band, trading phases |
| `analytics/`, `execution/`, `risk/` | Modules A and B; module C, simulation, TCA; portfolio |
| `api/`, `ops/`, `common/` | API, input fingerprints and lock status, shared utilities |

The web app (`web/`) has Front, Back and Risk workspaces; the local build adds Ops (data quality, pipeline, method).

---

## 17. Design decisions (ADRs)

| # | Decision | Rationale and consequence |
|---|---|---|
| ADR-1 | Bronze is zstd-compressed JSONL; raw messages are not stored in Postgres | Bronze is evidence and the replay source; files are cheap, append-only, easy to slice |
| ADR-2 | One engine process for normalisation and analytics; no Redis | A few dozen symbols need no separate queue; fewer parts, easier to reproduce |
| ADR-3 | The engine knows only event time and receives data through a `Source` interface | Deterministic replay makes results testable and lockable, and runs outside trading hours |
| ADR-4 | Store `timestamptz`; `session_date` and display in `Asia/Ho_Chi_Minh` | No timezone ambiguity |
| ADR-5 | Prices normalised to VND (`NUMERIC(18,2)`), quantities `BIGINT`, money as `Decimal` | Avoids confusing thousands of VND with VND across the two sources |
| ADR-6 | NEO is the source for all in-session metrics, alerts and risk; SSI only for history and reference data | One clear source; if NEO is missing the system says so rather than silently substituting SSI |
| ADR-7 | The source has no order client; a test blocks trading paths | The tool is read-only; every order is simulated |
| ADR-8 | Aggregate data into 15 s and 1 min bars before any rolling statistic | Streamed data is not evenly spaced |
| ADR-9 | Time-of-day baselines within the session | Liquidity is seasonal intraday (U-shaped); module A's current state is in section 9 |
| ADR-10 | The collector is separate from the engine and runs continuously on EC2 | Lost data cannot be re-collected; the engine can be fixed and replayed later |
| ADR-11 | Per-day hash locks with input fingerprints | Distinguishes data-driven from logic-driven change (section 11) |
| ADR-12 | Publish through a read-only database dump behind a Cloudflare Tunnel, web on Vercel | No inbound port, no engine on a small machine, collector keeps priority |
