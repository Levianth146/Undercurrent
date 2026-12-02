<div align="center">

# Undercurrent · Mạch Ngầm

**See what runs beneath the price.**
A market-structure and execution-risk platform for Vietnamese equities.

[🇻🇳 Tiếng Việt](README.md) · [🇬🇧 English](README.en.md) · [Public demo](https://undercurrent-roan.vercel.app) · [User guide](docs/USER_GUIDE.en.md) · [Architecture](docs/ARCHITECTURE.en.md) · [Financial logic](docs/FINANCE_LOGIC.en.md)

![Trade workspace](docs/img/trade.png)

</div>

> **An academic analysis tool, not investment advice.** Undercurrent **never places real orders** and does not forecast prices. Every order in the system is simulated.
>
> Individual final project for the course *Financial Application Software 1*, topic "Fintech innovation challenge with the NEO API / SSI".

---

## Contents

1. [What this product is](#1-what-this-product-is)
2. [Highlights](#2-highlights)
3. [Three questions, three modules](#3-three-questions-three-modules)
4. [A tour of the product](#4-a-tour-of-the-product)
5. [The layers, one by one](#5-the-layers-one-by-one)
6. [Technical runtime flow](#6-technical-runtime-flow)
7. [Financial logic](#7-financial-logic)
8. [Quick start](#8-quick-start)
9. [Configuration](#9-configuration)
10. [Repository layout](#10-repository-layout)
11. [Testing and result locks](#11-testing-and-result-locks)
12. [Safety and privacy](#12-safety-and-privacy)
13. [Limitations, stated plainly](#13-limitations-stated-plainly)
14. [Documentation map](#14-documentation-map)
15. [License and data](#15-license-and-data)

---

## 1. What this product is

A price board shows you **price** and **volume**. But the three most important questions for a large trader are not on the board:

| You ask yourself | Can the price board answer it? | Undercurrent answers with |
|---|---|---|
| "Is today's net foreign buying **real accumulation** or noise?" | Only a single running total | How unusual each minute is, whether the flow persists, and whether the price has reacted yet |
| "Is that thick 3-level book **real liquidity**?" | It only shows resting orders | Whether large orders get **pulled** as price approaches, and how fast the book recovers after being swept |
| "If I send **10 billion VND**, how much do I slip, and do I breach a limit?" | No | An estimated cost *range*, time to execute, and a PASS / WARN / REJECT limit gate with reasons |

The name **Mạch Ngầm** (Undercurrent) comes from this: all three are currents *below the surface* that never appear on the price board.

**Who it is for.** Analysts and traders at small funds, brokers serving institutional clients, and large individual investors (roughly 1 to 10 billion VND per order and up). Secondary users: risk managers (limits, concentration, days-to-liquidate) and market-microstructure researchers.

**What it is not.** Not a buy/sell signal. Not a price forecast. Not a real order router. Not proof of manipulation: the flags are *indications*, always shown with the number, the threshold and the source so you can judge for yourself.

---

## 2. Highlights

| | Highlight | Why it matters |
|---|---|---|
| 🔁 | **Deterministic replay** | Same data in, same result out, byte for byte. The engine reads only an "event clock", never the system time, so results are verifiable and the demo runs outside trading hours. |
| 🔒 | **Per-session hash locks** | Each session's results are hashed and recorded in a lock file. `verify_locks` tells you whether a change came from **input data** or from **logic**. Nobody quietly edits numbers. |
| 🧮 | **Formulas are a contract** | Every metric has an entry in `FORMULAS.md`, every threshold lives in `configs/*.yaml`, every function cites its formula section. No magic numbers in code. |
| 🕵️ | **Phantom-liquidity detection** | Separates orders that were *filled* from orders that were *cancelled*, tells *repricing* (REPRICE) from *pulling* (PULL), and filters out noise from a flickering book replica. |
| 🧭 | **Limitations shown next to results** | Quality flags (`WARMUP_SAME_SESSION`, `STALE_BOOK_ASOF`, `FLAT_PROFILE`, …) appear with the number. Missing data is shown as "no data", never as 0. |
| 🛡️ | **Safe by design** | No order-placing client exists in the source, and a test blocks every NEO trading path. The public build is read-only and holds no provider credentials. |
| 🧪 | **Layered testing** | Hand-computed formula fixtures, Hypothesis invariants, fault injection (disconnects, duplicates, out-of-order, token expiry), browser e2e. |
| 🌐 | **Bilingual, two themes** | Vietnamese / English, light / dark; standard finance terms (OBI, VWAP, bps, ATO, ATC) stay untranslated. |

---

## 3. Three questions, three modules

### A. Foreign Flow Radar: is foreign money quietly accumulating?

Every minute, for every symbol, the system measures four things:

1. **Unusualness:** how far this minute's net foreign flow departs from "normal" (robust z-score, resistant to outliers).
2. **Persistence:** whether same-direction deviations accumulate (CUSUM). One spiky minute is not accumulation; ten consecutive minutes are.
3. **Has the price reacted:** if foreigners buy heavily and price barely moves, that is **stealth accumulation** (STEALTH). If price already ran, it is aggressive accumulation (AGGRESSIVE). If price moves against the flow, it is being absorbed (ABSORPTION).
4. **Context:** foreign share of turnover, remaining foreign room, foreign flow on index futures.

The output is a classification (stealth accumulation, aggressive accumulation, distribution, two-way signal, …) with an alert carrying numbers and an explanation.

### B. Book Integrity: is the order book a liquidity trap?

From 3-level order-book snapshots the system measures spread in ticks, depth in VND, imbalance (OBI / WOBI) and order-flow imbalance (OFI). What sets it apart is **separating cancellations from executions**: when depth drops, how much was trading and how much was cancelling? That lets it detect:

- **PULL:** a large "wall" withdrawn as price approaches.
- **REPRICE:** the wall merely moved to a more aggressive price (not a pull).
- **SWEEP + resilience:** the book was swept; how long until the best quote recovers.
- **THIN_BOOK** and the **LIQUIDITY_TRAP ("phantom-liquidity indication")** flag when several signs coincide.

### C. Pre-trade Impact & Limit Gate: what will a large order cost?

Enter symbol, side and value (for example 10 billion VND). Before you act you get:

- How much fills immediately within the 3 displayed levels, and at what VWAP.
- Total cost (bps and VND) as a **range** for κ ∈ [0.5, 1.0].
- Time needed if you participate at most ρ% of market volume.
- Whether the average price would breach ceiling/floor.
- A limit gate: each check as PASS / WARN / REJECT with measured value, threshold and reason.
- Optionally **simulate the fill** on replayed data and compare forecast with realised cost (TCA).

### Supporting modules

Data-quality (DQ) checks · NEO vs SSI reconciliation · simulated portfolio (NAV, weights, HHI, days-to-liquidate, stress) · simulated execution and TCA · VN30F1M futures basis against VN30.

---

## 4. A tour of the product

The UI has four workspaces (the public build hides Ops):

| Workspace | Screens | Use it to |
|---|---|---|
| **Front** | Overview · Foreign flow · Book integrity · Pre-trade | See the three answers A, B, C for a session |
| **Back** | Simulated orders & TCA · Portfolio · Batch evaluation | Follow simulated orders, the portfolio and forecast accuracy |
| **Risk** | Risk overview | Limits, rejected orders, A/B on current holdings, cash and T+2 |
| **Ops** (local build only) | Data quality · Pipeline · Method & limits | Inspect data and read the method |

![Risk](docs/img/risk.png)
![Post-trade](docs/img/post-trade.png)

Step-by-step instructions for every screen: [`docs/USER_GUIDE.en.md`](docs/USER_GUIDE.en.md).

---

## 5. The layers, one by one

The system is a stack of layers; each has **one responsibility** and talks only to its neighbours.

```text
 ┌─────────────────────────────────────────────────────────────────────────────┐
 │ L7  UI              web/ (React, ECharts) — displays only, computes no money │
 ├─────────────────────────────────────────────────────────────────────────────┤
 │ L6  API             FastAPI /v1 — read-only when public; C computed on demand │
 ├─────────────────────────────────────────────────────────────────────────────┤
 │ L5  STORAGE         PostgreSQL 16 + TimescaleDB (8 schemas)                   │
 ├─────────────────────────────────────────────────────────────────────────────┤
 │ L4  ANALYTICS       A (foreign) · B (book) · C (pre-trade) · simulation · TCA │
 │                     · portfolio risk · basis                                  │
 ├─────────────────────────────────────────────────────────────────────────────┤
 │ L3  BARS & BASELINE 15 s / 1 min bars · time-of-day baselines                 │
 ├─────────────────────────────────────────────────────────────────────────────┤
 │ L2  NORMALISE & DQ  decode · units · timezone · duplicates · ordering · flags │
 ├─────────────────────────────────────────────────────────────────────────────┤
 │ L1  BRONZE          raw messages, zstd, append-only — the evidence            │
 ├─────────────────────────────────────────────────────────────────────────────┤
 │ L0  COLLECTION      collector on EC2: NEO WebSocket/REST + SSI REST           │
 └─────────────────────────────────────────────────────────────────────────────┘
```

| Layer | Responsibility | Hard rule | Directory |
|---|---|---|---|
| **L0 Collection** | Receive NEO (stream and REST) and SSI (history). Auto-reconnect, token refresh, rate limiting. | ≤ 4 requests/s (NEO allows 5); never call an order endpoint. | `collector/`, `providers/` |
| **L1 Bronze** | Write messages verbatim, zstd-compressed, by day and hour. | Append-only. Lost data cannot be re-collected, so this layer is isolated from everything else. | `bronze/` |
| **L2 Normalise & DQ** | Bring everything to one unit (whole VND, shares) and one timezone; drop duplicates, stale frames, crossed/locked books; record problems in `ops.dq_issue`. | Unit conversion happens **only** in mappers. | `normalize/`, `dq/`, `store/` |
| **L3 Bars & baselines** | Turn an irregular stream into evenly spaced bars; build "same time of day on prior sessions" baselines. | A value at time t uses only data ≤ t (no look-ahead). | `bars/` |
| **L4 Analytics** | Compute A, B, C, simulation, TCA, risk. | Every formula matches `FORMULAS.md`; thresholds read from `configs/`. | `analytics/`, `execution/`, `risk/` |
| **L5 Storage** | Store bars, metrics, alerts, simulated orders. | `timestamptz`; `session_date` in `Asia/Ho_Chi_Minh`. | `store/`, `docs/schema.sql` |
| **L6 API** | Serve data; compute pre-trade on request. | Public build: read-only, rate-limited, no provider credentials. | `api/` |
| **L7 UI** | Display; never computes financial figures itself. | UI strings live in vi/en catalogues. | `web/` |

Two "axes" cut across the layers:

- **Time axis:** the *event clock* (the engine never reads system time) → deterministic replay.
- **Trust axis:** *hash locks* and *quality flags* → know which number to trust and why.

Per-layer detail, design decisions (ADRs) and the deployment model: [`docs/ARCHITECTURE.en.md`](docs/ARCHITECTURE.en.md).

---

## 6. Technical runtime flow

### 6.1 From message to alert

```text
        EC2 (Elastic IP registered with NEO)
 NEO WS + REST ─► collector ─► bronze/<date>/NEO/<topic>-<hour>.jsonl.zst
                                       │  copied to dev machine, byte counts verified
                                       ▼
 SSI REST ─► ssi_backfill ─► bronze/<date>/SSI/…           (daily history, reference)
                                       │
                    cycle:  ssi ─► ingest ─► engine    (re-runs only when inputs change)
                                       │
   ingest : decode · normalise · quality checks · write snapshots
   engine : event clock ─► 15 s / 1 min bars ─► modules A, B ─► alerts
                                                └► simulated fills ─► TCA
                                       ▼
        PostgreSQL + TimescaleDB ─► FastAPI /v1 ─► Web
        (module C computed on request)
```

### 6.2 How an alert is born (module A)

```text
NEO message (cumulative: foreign buy/sell volume, total traded value)
   │  drop duplicates / stale frames (DQ)
   ▼
monotone series  C(t) = running max   ← a "dipping" frame never creates negative flow
   │  per 1-minute bar difference
   ▼
ΔNFV = (Δforeign buy vol − Δforeign sell vol) × bar VWAP
   │  against same-time-of-day baseline  →  robust z  (zA)
   ▼
CUSUM (S⁺ / S⁻) accumulating zA clipped to ±5     ← is it persistent?
   │  S⁺ > h = 4 and dominant over S⁻ ?
   ▼
did price react? (R_run vs σ_run) + foreign share FShare
   │
   ▼
class: STEALTH / AGGRESSIVE / ACCUMULATION / DISTRIBUTION / MIXED
   │  held ≥ 3 consecutive bars (hysteresis) + 10-minute cooldown
   ▼
alert with: value, threshold, multiple of threshold, quality flags, NEO source
```

### 6.3 A pre-trade request (module C)

```text
POST /v1/pretrade {symbol, side, notional, as_of, ρ, limit?}
   1. pick the latest "accepted" book with time ≤ as_of
   2. check data freshness (STALE_BOOK_ASOF, INDICATIVE_ONLY)
   3. Q = notional / reference price, rounded down to a 100-share lot
   4. walk the 3 visible levels  →  Q_vis, VWAP_vis, % filled immediately
   5. square-root impact  →  range [I_lo, I_hi] in bps and VND
   6. execution schedule from ρ and expected per-minute volume
   7. limit gate: 12 checks PASS/WARN/REJECT  →  worst result
   8. book-integrity context (recent PULL? → VISIBLE_DEPTH_UNRELIABLE)
   ◄── {Q, Q_vis, VWAP_vis, impact_bps:[lo,hi], cost_vnd, minutes|days, flags, checks, data_as_of}
```

### 6.4 Run modes

| Mode | Data source | NEO account needed? | Use when |
|---|---|---|---|
| **REPLAY** | Re-reads stored bronze in order | No | Demo, testing, locking results, repo readers |
| **LIVE** | NEO real-time WebSocket | Yes, plus a registered IP | Collection on EC2 |
| **PUBLIC_READONLY** | Database pre-built from locked sessions | No | The public demo |

---

## 7. Financial logic

This section explains *why* the numbers mean something. The full version with worked examples: [`docs/FINANCE_LOGIC.en.md`](docs/FINANCE_LOGIC.en.md). The exact specification of every formula: [`docs/FORMULAS.md`](docs/FORMULAS.md).

### 7.1 Foundations: Vietnamese market rules

| Item | Rule used by the system |
|---|---|
| HOSE tick size | < 10,000 VND: 10 · 10,000 to under 50,000: 50 · 50,000 and above: 100 |
| Board lot | 100 shares |
| Daily price band | HOSE ±7%, HNX ±10%, UPCoM ±15% |
| HOSE sessions | ATO 09:00–09:15 · continuous 09:15–11:30 · lunch · 13:00–14:30 · ATC 14:30–14:45 · put-through 14:45–15:00 |
| Settlement | T+2: shares bought today are sellable from the afternoon of T+2 |
| Sell tax | 0.1% of sale value (broker fee is configurable in `configs/fees.yaml`, currently an illustrative value) |

Microstructure statistics **exclude** ATO, ATC, put-through and the lunch break, because the book then is indicative, not continuously matched liquidity.

### 7.2 Three statistical ideas used repeatedly

- **Robust z-score:** measures "how far off" with the median and MAD instead of mean and standard deviation, so a few spiky minutes do not break the yardstick. A *scale floor* (50 million VND) stops quiet minutes from inflating z.
- **CUSUM:** accumulates small same-direction deviations and alarms only past threshold `h = 4`. It catches *persistent* flow that a single threshold misses.
- **Time-of-day baseline:** intraday volume is U-shaped (busy at open and close). Compare 09:20 with 09:20 on prior sessions, not with the daily average.

### 7.3 Foreign flow (A) in one sentence

`ΔNFV = (added foreign buy volume − added foreign sell volume) × bar VWAP`, then normalised with a robust z, accumulated with CUSUM, then checked against the price response. The foreign *value* fields reported by NEO are **not** used because they oscillate; the system derives value from (monotone) volume times VWAP.

### 7.4 Phantom liquidity (B) in one sentence

Depth can drop because of **trades** (real) or **cancels** (possibly phantom). The system allocates traded volume to price levels on a *virtual book*; the remainder is cancellation. A large wall (≥ 90th percentile) that loses ≥ 80% as price approaches, and does not come back within 1 second, is a **PULL**. Two or more same-side PULLs within 5 minutes plus an abnormal cancel ratio (zCR ≥ 3) raise `LIQUIDITY_TRAP`.

### 7.5 Cost of a large order (C) in one sentence

```text
I_bps(Q; κ) = 0.5 × spread_bps  +  κ × σ_daily × √(Q / ADV20) × 10⁴        κ ∈ {0.5, 1.0}
```

Half the spread is the cost of crossing the bid-ask gap; the square-root term is price impact, growing with the square root of the order relative to 20-day average liquidity (square-root law; Almgren et al. 2005; Tóth et al. 2011). κ is not calibrated on our own executions, so the result is a **range**, not a point.

**Illustrative example (assumed numbers, not real data).** Buy 40,300 shares (~10 bn VND at ~248,000 VND), spread 4 bps, daily σ 2%, ADV20 = 400,000 shares:

| κ | Impact | Approx. cost |
|---|---|---|
| 0.5 | 2 + 0.5 × 0.02 × √0.10075 × 10⁴ ≈ **33.7 bps** | ≈ 33.7 million VND |
| 1.0 | 2 + 1.0 × 0.02 × √0.10075 × 10⁴ ≈ **65.5 bps** | ≈ 65.4 million VND |

At ρ = 10% and a flat ADV20/225 volume per minute, execution takes about 227 minutes (≈ 3.8 hours).

### 7.6 The limit gate

Twelve checks, each returning PASS / WARN / REJECT; the overall result is the **worst** check:

| Group | Check | Warn / reject (defaults) |
|---|---|---|
| Order | Max order notional | 5 bn / 20 bn |
| Liquidity | Share of ADV20 | 5% / 10% |
| Post-trade portfolio | Single-name weight · HHI · Top 3 | 20% / 30% · 0.25 / 0.35 · 60% / 75% |
| Portfolio liquidity | Days to exit the position | 1 / 3 days |
| Market rules | Expected average price vs ceiling/floor · quantity a multiple of the 100 lot | per `market_rules.yaml` |
| Resources | Enough cash (buy) · enough T+2-settled shares (sell) | |
| Compliance | Restricted symbol · self-cross with a working order | |
| Data | Data quality | missing → REJECT; stale/indicative → WARN |

The values live in `configs/limits.yaml`, not in code.

### 7.7 Simulated fills and TCA

A simulated order is a *taker* only. It fills on the **future** data of a replayed session, at most ρ × market volume per interval, with a **phantom-liquidity guard**: liquidity that vanished with no trade may not be filled (`PHANTOM_REFUSED`). TCA (Perold 1988) splits cost into decision-to-arrival delay, execution slippage, fees, and the opportunity cost of the unfilled part.

> ⚠ **Known bias:** replay is *open-loop* (a simulated order does not move later prices), so realised cost is biased **low** relative to the square-root forecast, which includes permanent impact. Every accuracy table must carry this caveat.

### 7.8 Portfolio risk

`NAV = cash + Σ q·P`, `w = q·P / NAV`, `HHI = Σ w²`, `Top-K = sum of the K largest weights`; days-to-liquidate `LD = |q|·P / (ρ·ADV20)`; market stress of −5/−10/−15% through a beta estimated from SSI history (≥ 60 observation pairs, otherwise β = 1 with a flag); liquidity stress: spread ×2.

---

## 8. Quick start

Three ways, from easiest to most complete.

### Option 1. Open the public build (nothing to install)

Open **https://undercurrent-roan.vercel.app**. Read-only, 10 locked sessions (2026-11-16 to 2026-11-30). See the [User guide](docs/USER_GUIDE.en.md) for what to look at.

### Option 2. Run locally on sample data (REPLAY)

Requirements: Docker, [uv](https://docs.astral.sh/uv/), Node.js 20+, `make`.

```bash
git clone <repo-url> && cd Undercurrent

cp .env.example .env              # fill in local values; do NOT commit .env
                                  # set a non-empty UC_API_KEY if you want to try cancelling simulated orders
uv sync                           # install Python dependencies
docker compose up -d db           # PostgreSQL + TimescaleDB
uv run alembic upgrade head       # create the schema in a fresh database

# replay the sample slice (writes to the database: use a fresh one only)
make replay DATE=2026-11-16 BRONZE_ROOT=tests/fixtures/neo/bronze_slice_2026-11-16

make api                          # API at http://127.0.0.1:8000
cd web && npm install && npm run dev    # UI at http://localhost:5173
```

REPLAY mode needs **no** NEO or SSI account. The sample slice is only a few seconds long (~1.3 MB): enough to run the pipeline, not enough to produce many alerts, and many metrics will carry warm-up flags (`WARMUP_*`). For the full picture use the public build.

Quick check that the API is up:

```bash
curl -s http://127.0.0.1:8000/v1/mode
curl -s http://127.0.0.1:8000/v1/sessions
```

### Option 3. Run on real data (LIVE, for the project owner)

Needs a VPBankS NEO account and a registered IP; runs on EC2. Repo readers do **not** need this. See [`infra/ec2/README.md`](infra/ec2/README.md) and [`docs/DEPLOY.md`](docs/DEPLOY.md).

### Common commands

| Command | Purpose |
|---|---|
| `make api` / `make api-dev` | Run the API / run it with auto-reload on `src/` changes |
| `make replay DATE=…` | Replay one stored session |
| `make dq-report DATE=…` | Data-quality report for one session |
| `make foreign-report DATE=…` · `make book-report DATE=…` | Module A / B reports |
| `make book-inspect DATE=… EVENT_ID=…` | Inspect one book event |
| `make pretrade DATE=… NOTIONAL=10000000000 SYMBOL=VIC` | Pre-trade from the command line |
| `make batch-eval DATES="…" N=100 SEED=42` | Batch TCA evaluation |
| `make lint` · `make test` · `make check` | Code checks |
| `make collector` · `make health` | Real-time collection and health check (EC2 only, needs `.env`) |

---

## 9. Configuration

All parameters live in `.env` (template: [`.env.example`](.env.example), which holds no real values) and `configs/*.yaml`.

| Group | Contents |
|---|---|
| Mode | `APP_MODE` (`REPLAY` or `LIVE`), `REPLAY_DIR`, `REPLAY_SPEED` |
| Database | `DATABASE_URL`, `POSTGRES_*` |
| NEO / SSI | service credentials and URLs (LIVE mode or backfill only) |
| API | `UC_API_KEY` (for cancelling simulated orders locally), `PUBLIC_READONLY` |
| Error tracking | `SENTRY_DSN_*` (off by default) |

| Config file | Contents |
|---|---|
| `configs/analytics.yaml` | Thresholds and windows for modules A, B, basis |
| `configs/limits.yaml` | Pre-trade gate limits, ρ, κ |
| `configs/fees.yaml` | Broker fee and sell tax |
| `configs/market_rules.yaml` | Tick size, lot, price band, sessions, holidays |
| `configs/universe.yaml` | Tracked universe (VN30, indices, front-month future) |
| `configs/dq.yaml` | Data-quality thresholds |
| `configs/portfolio_demo.yaml` | Fictional simulated portfolio for pre-trade |

Changing a threshold in YAML does **not** require a code change. But for a locked session a threshold change alters `config_hash`, so the re-lock procedure applies (section 11).

---

## 10. Repository layout

```text
src/undercurrent/
  collector/   NEO WS/REST collection, bronze writing, health checks
  providers/   NEO and SSI clients, field and unit mapping
  normalize/   canonical models, units, time
  dq/          data-quality checks, reconciliation
  store/       bronze reader, Postgres writer, ingest
  sources/     event sources: ReplaySource, LiveSource
  bars/        15 s and 1 min bars, time-of-day baselines
  market_rules/ tick, lot, price band, trading phases
  analytics/   module A (foreign), B (book), alerts
  execution/   pre-trade C, simulated fills, TCA, batch eval
  risk/        portfolio, concentration, liquidity, stress
  engine/      replay/live orchestration, run_id
  cycle/       incremental run: ssi → ingest → engine
  api/         FastAPI /v1, public read-only mode
  ops/         input fingerprints, lock status
  common/      settings, logging, per-module logic versions
web/           React + TypeScript UI
configs/       thresholds, limits, fees, market rules
docs/          documentation (see section 14), schema.sql, docs/locks/
infra/         systemd units, database scripts, Cloudflare Tunnel
scripts/       verify_locks, NEO↔SSI recon, one-off tools
tests/         unit, property, contract, golden, integration, faults, e2e
```

---

## 11. Testing and result locks

```bash
make quick     # fast loop while editing (ruff, mypy, selective pytest, vitest)
make check     # full gate before calling work done: ruff, mypy, parallel pytest, e2e when web/api changed, web checks
```

| Tier | What it checks |
|---|---|
| **Unit, hand-computed fixtures** | Formulas match numbers worked by hand (for example VIC 10 bn: Q = 40,300, Q_vis = 7,500, VWAP_vis = 248,289.33). |
| **Properties (Hypothesis)** | Invariants: OBI ∈ [−1, 1], cost does not decrease as volume grows. |
| **Contract and golden** | API shapes and reference outputs do not change by accident. |
| **Fault injection (`tests/faults`)** | NEO disconnects, SSI rewriting price history, duplicates, out-of-order, token refresh. |
| **Safety** | `tests/test_no_trading.py` blocks every order path in `src/`. Another test stops the API from importing provider clients. |
| **Browser e2e** | Playwright boots its own API on a free port. |
| **Memory** | Data is processed as a stream; a memory regression test guards it. |

### Hash locks: knowing for sure whether a number changed

Each locked session has output hashes (bars; module A metrics and alerts; module B book events and alerts) plus an `inputs` block describing the input data. `scripts/verify_locks.py` re-runs and classifies every mismatch:

| Label | Meaning | Action |
|---|---|---|
| `INPUTS_CHANGED[...]` | Input data changed | Re-lock with the new `inputs` block, **no** logic-version bump |
| `LOGIC_DRIFT` | Same inputs, different output | Bump the affected `MODULE_LOGIC` |
| `UNATTRIBUTED` | Cause cannot be attributed | Treat as a logic change |

Every re-lock needs a per-day diff report and the owner's approval; a logic change and a data change are never mixed in one re-lock. All locked sessions currently verify.

---

## 12. Safety and privacy

- **No path to real orders.** The source holds no order-placing client; a test scans `src/` to make sure. Every order is a simulated record (`is_simulated = TRUE`).
- **No account/asset endpoints.** The portfolio is simulated.
- **No secrets in the repo.** Keys, tokens, account numbers and the server IP are read from the environment; logs and error reports are scrubbed.
- **Public build:** read-only (every write method returns 403, except `POST /v1/pretrade`, which only computes), per-IP rate limits, and the API refuses to start if the environment holds provider credentials. Endpoint audit: [`docs/PUBLIC_API_AUDIT.md`](docs/PUBLIC_API_AUDIT.md).
- **Public ops data** follows a narrow allowlist (run status, scrubbed DQ issues, run identifiers).

---

## 13. Limitations, stated plainly

Results are *indications*, not proof. What to know before interpreting them:

- **Only 3 book levels**, as snapshots: no individual orders, hidden orders, or cancellations outside the visible window.
- **Few sessions** (10 locked), so baselines and every statistic are small-sample.
- **Module A currently compares against same-session history**, not the same time of day on earlier sessions; every module A alert carries `WARMUP_SAME_SESSION`. This is the next piece of work.
- **κ comes from the literature**, not calibrated on the system's own executions.
- **Simulated fills are taker-only and open-loop**: no queue position, no market reaction to our orders, so TCA is biased low.
- **Broker fees are illustrative** and must be replaced by the published schedule before real use.
- **The execution schedule** uses a flat ADV20/225 volume rather than the true U-shape.

Full list with reasons and remedies: [`docs/LIMITATIONS.en.md`](docs/LIMITATIONS.en.md).

---

## 14. Documentation map

Each document has a Vietnamese version (`*.md`) and an English version (`*.en.md`) unless noted. Index: [`docs/README.md`](docs/README.md).

| You want to | Read |
|---|---|
| **Use** the product | [`docs/USER_GUIDE.en.md`](docs/USER_GUIDE.en.md) |
| Understand **how the system is designed** | [`docs/ARCHITECTURE.en.md`](docs/ARCHITECTURE.en.md) |
| Understand the **financial logic** in plain words | [`docs/FINANCE_LOGIC.en.md`](docs/FINANCE_LOGIC.en.md) |
| Look up an **exact formula** | [`docs/FORMULAS.md`](docs/FORMULAS.md) (English, source of truth) |
| Know the **limitations** | [`docs/LIMITATIONS.en.md`](docs/LIMITATIONS.en.md) |
| Look up **tables** | [`docs/DATA_DICTIONARY.md`](docs/DATA_DICTIONARY.md) · [`docs/schema.sql`](docs/schema.sql) |
| Look up **NEO/SSI fields and units** | [`docs/NEO_FIELDS.md`](docs/NEO_FIELDS.md) |
| **Deploy** | [`docs/DEPLOY.md`](docs/DEPLOY.md) · [`infra/ec2/README.md`](infra/ec2/README.md) |
| Audit the **public API** | [`docs/PUBLIC_API_AUDIT.md`](docs/PUBLIC_API_AUDIT.md) |
| Error tracking | [`docs/OBSERVABILITY.md`](docs/OBSERVABILITY.md) |
| UI conventions | [`docs/DESIGN.md`](docs/DESIGN.md) |
| Original plan and scope | [`docs/PLAN.md`](docs/PLAN.md) · outstanding work: [`docs/BACKLOG.md`](docs/BACKLOG.md) |

---

## 15. License and data

The source code belongs to the author. Market data belongs to its providers (VPBankS, SSI) and is **not** redistributed in this repository, apart from the small samples in `tests/fixtures/`. Before sharing the public build widely, check both providers' redistribution terms.

<div align="center">

*An academic analysis tool, not investment advice.*

</div>
