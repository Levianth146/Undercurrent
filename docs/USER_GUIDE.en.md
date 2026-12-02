# Undercurrent User Guide

[🇻🇳 Tiếng Việt](USER_GUIDE.md) · 🇬🇧 English

This guide is for people who have **never used** Undercurrent. You do not need to program. If you want to understand *why* a number means something, also read [`FINANCE_LOGIC.en.md`](FINANCE_LOGIC.en.md).

> **An academic analysis tool, not investment advice.** No order is sent to the market. Every "order" in the product is simulated.

---

## Contents

1. [Choose how to use it](#1-choose-how-to-use-it)
2. [Getting to know the screen](#2-getting-to-know-the-screen)
3. [Scenario 1: is foreign money accumulating?](#3-scenario-1-is-foreign-money-accumulating)
4. [Scenario 2: can I trust the order book?](#4-scenario-2-can-i-trust-the-order-book)
5. [Scenario 3: what does a 10 bn order cost?](#5-scenario-3-what-does-a-10-bn-order-cost)
6. [Back office: simulated orders, portfolio, evaluation](#6-back-office-simulated-orders-portfolio-evaluation)
7. [Risk](#7-risk)
8. [Operations (local build)](#8-operations-local-build)
9. [Using the API directly](#9-using-the-api-directly)
10. [Using the command line](#10-using-the-command-line)
11. [Reading the quality flags](#11-reading-the-quality-flags)
12. [Troubleshooting](#12-troubleshooting)
13. [Frequently asked questions](#13-frequently-asked-questions)

---

## 1. Choose how to use it

| You are | How | Time |
|---|---|---|
| A viewer, lecturer, recruiter | **Public build:** open https://undercurrent-roan.vercel.app | 0 minutes of setup |
| Someone who wants to run it or read the code | **Run locally** on sample data (see [`README.en.md`](../README.en.md#8-quick-start)) | about 10 to 15 minutes |
| The project owner | **LIVE** on EC2 (see [`DEPLOY.md`](DEPLOY.md)) | |

**Public build vs local build**

| | Public | Local |
|---|---|---|
| View A, B, C, risk, portfolio, simulated orders | Yes | Yes |
| Run pre-trade (computation) | Yes | Yes |
| Place and cancel simulated orders | **No** (read-only) | Yes |
| Ops workspace (DQ, pipeline) | Hidden | Yes |
| List of rejected pre-trades on the Risk screen | Empty (stated on screen) | Yes |
| Data | 10 locked sessions (2026-11-16 to 2026-11-30) | Whatever your database holds |

---

## 2. Getting to know the screen

```text
┌ Menu bar: Undercurrent · Session · Theme · Language · Refresh ────────────────────┐
├ Context bar: session date · time slot · symbol ───────────────────────────────────┤
│ ┌ Workspaces: Front | Back | Risk | Ops ┐                                          │
│ │ Module tree (left) │ Work area (centre, tabbed, splittable and draggable)     │  │
│ └──────────────────────────────────────────────────────────────────────────────┘ │
├ Status bar: REPLAY/LIVE mode · NEO · SSI · data_as_of · DQ · config hash ─────────┤
└───────────────────────────────────────────────────────────────────────────────────┘
```

**Basic actions**

| Task | How |
|---|---|
| Switch language (Vietnamese/English) | **Language** menu |
| Switch light/dark theme | **Theme** menu |
| Pick a session | Context bar → date picker, or menu **Session → Latest complete session** |
| Pick a symbol | Context bar (or pick one in a table) |
| Jump to a module | `Ctrl+K` (macOS: `⌘K`) opens the command palette; type a module name |
| Export a chart | Menu **Export active chart PNG** |
| See the data's time | Status bar → `data_as_of` (always GMT+7) |

**The four workspaces**

| Workspace | Modules |
|---|---|
| **Front** | Overview · Foreign flow · Book integrity · Pre-trade |
| **Back** | Simulated orders (Blotter/TCA) · Portfolio · Batch eval |
| **Risk** | Risk overview (plus Foreign flow and Book integrity) |
| **Ops** | Data quality · Pipeline · Method & limits |

**Colour and symbol conventions** (the Vietnamese price-board convention; colour never stands alone: it comes with ▲ ▼ or a shape)

- Green = up · Red = down · Yellow = reference · Purple = ceiling · Blue = floor.
- Levels: **Info** (ring) · **Notice** (yellow dot) · **Warning** (orange triangle) · **Reject** (red square).
- Missing data shows as text ("No data for this session"), **never as 0**.

---

## 3. Scenario 1: is foreign money accumulating?

**Goal:** find symbols where foreigners buy (or sell) steadily and price has not yet reacted.

1. Open the **Front** workspace and pick a session in the context bar.
2. Go to **Overview**: see market-wide foreign flow per minute and the **Latest alerts** list. Filter by level with **Alert severity**.
3. Go to **Foreign flow**:
   - **Ranking:** prioritised by class (stealth → aggressive → generic), then strongest CUSUM. The *Strongest CUSUM S+* and *S−* boxes show standout buyers and sellers.
   - Drag the **time slot** to see the state at any minute of the session.
   - Pick a symbol: the **1m net flow** chart and **Symbol alerts**.
4. Reading an alert: each line states the **class**, the **net amount and minutes** of the run, the **CUSUM value against its threshold**, and the **multiple of the threshold**.

**Reading the labels**

| Label | Understand it as |
|---|---|
| Stealth accumulation (STEALTH_ACCUMULATION) | Foreigners buy steadily with a high share of turnover; price barely moves |
| Aggressive accumulation (AGGRESSIVE_ACCUMULATION) | Price has already run with the buying |
| Generic accumulation (ACCUMULATION) | Steady buying but not meeting either condition above |
| Distribution (…DISTRIBUTION) | The same on the sell side |
| Two-way signal (MIXED) | Both buy and sell have runs; no direction concluded |
| Price against the flow (ABSORPTION) | Foreigners accumulate but price still falls: someone else is selling harder |
| Spike (FLOW_SPIKE) | One unusual minute that has not become a run |

> **Remember:** every alert in this module currently carries `WARMUP_SAME_SESSION` (compared with *same-session* history), so severity is capped at "Info". See [`LIMITATIONS.en.md`](LIMITATIONS.en.md). Use the results to *choose symbols worth a closer look*, not to make buy/sell decisions.

---

## 4. Scenario 2: can I trust the order book?

**Goal:** tell whether the three visible price levels are real liquidity.

1. Go to **Book integrity** (Front workspace).
2. **Ranking:** symbols with an open liquidity-trap flag at the selected slot. If empty, the message says "No open liquidity traps at this slot".
3. Pick a symbol and look at:
   - **1m price + events:** the price line with PULL, REPRICE, SWEEP and STALE markers. Filter with the *Sweep* and *Stale* buttons.
   - **Liquidity terrain:** a depth surface over time and price level (3D or a 2D heat map).
   - **Events list** → click an event to open the **Event inspector**: the book **before** and **after**, the **bid/ask** side, quantity and value.
4. Toggle **Whole day** or **Slot window** to see the whole session or just around the slot.

**Reading it**

| You see | It means |
|---|---|
| **PULL** | A large wall withdrawn as price approaches (a phantom-liquidity indication) |
| **REPRICE** | The wall moved to a more aggressive price; *not* a pull |
| **SWEEP** | An order consumed the entire best-price queue |
| **Stale book / min** | How many flickering book states were dropped (a data-quality indicator) |
| **LIQUIDITY_TRAP** | ≥ 2 same-side PULLs within 5 minutes plus an abnormal cancel ratio |

> This is a **descriptive indication**, not proof of manipulation: the data has only 3 levels and shows no individual orders.

---

## 5. Scenario 3: what does a 10 bn order cost?

**Goal:** know the cost, the time and any limit breach *before* placing.

1. Open **Pre-trade** (Front → Pre-trade). Before you run it, the screen shows **Context at as_of**: the portfolio position and book data.
2. Fill in the form:

| Field | Meaning | Note |
|---|---|---|
| **Symbol** | The stock to trade | Must be in the tracked universe (VN30); futures are unsupported |
| **Side** | Buy / Sell | |
| **Notional** or **Quantity** | Choose **one** of the two | Quantity must be a multiple of 100; notional must be > 0 |
| **Limit price** | Optional; this is the *order's* limit, not the ceiling/floor | Must be on tick and inside the session band |
| **Participation ρ** | Default 0.10 (10% of market volume) | The ± buttons change it by 0.05 |
| **Portfolio** | The simulated portfolio used for the limit checks | |
| **As-of time** | Taken from the date and slot in the context bar | To change it, change the context bar |

3. Press **Run pre-trade (impact cost + limit gate)**.

**Reading the result, top to bottom**

| Block | Content | How to read it |
|---|---|---|
| **Summary** | Order quantity, quantity fillable immediately in the visible book (**% of visible book**), **Order / visible depth** | If the order is many times the visible depth, most of it must fill gradually |
| **Impact band (bps)** and **Cost (VND)** | `Impact low` to `Impact high` (κ = 0.5 to 1.0) | Use the **high end** to plan for the bad case |
| **Est. minutes / Est. days** | Time if participation stays ≤ ρ | Longer than a session shows days |
| **Walk the book** | Each price level, quantity filled, VWAP | See how deep the order eats |
| **Limit checks** | 12 checks, each row with **measured value**, **threshold**, **PASS/WARN/REJECT** and reason | The overall result is the worst check |
| **Flags** | `VISIBLE_DEPTH_UNRELIABLE`, `FLAT_PROFILE`, `STALE_BOOK_ASOF`, `MULTI_DAY`, `BAND_BREACH_LIKELY`, … | See section 11 |
| **Cost curve** | Impact against order value, with WARN/REJECT threshold lines | See how cost rises with order size |
| **Cost surface** | Impact against order value × time of day (3D or 2D heat map) | Pick a cheaper time to place |

4. **(Local build only)** If the result is PASS or WARN, press **Place simulated order**. The confirm box reminds you: *"Simulated order — will not be sent to the market."* A REJECT order does not enter the queue. The public build hides this button.

**A real worked reading** (VIC, 2026-11-16 13:04, buy 10 bn): the order is 40,300 shares, but the visible book fills only 7,500 (18.6%). A major part (6,900 shares at level 3) is withdrawn about 34.5 seconds later; pre-trade at 13:04:38 flags the visible depth as unreliable. Calculation detail: [`FINANCE_LOGIC.en.md`](FINANCE_LOGIC.en.md#73-step-2-walk-the-visible-book).

---

## 6. Back office: simulated orders, portfolio, evaluation

### 6.1 Simulated orders and TCA (Blotter)

The **Simulated orders** table lists every simulated order. Select one to see:

- **Fills vs time:** child fills and fill prices against the arrival price.
- **IS (bps), Fee (VND), Refused qty and reason:** liquidity that vanished without a trade is refused (`PHANTOM_REFUSED`), split into "at a PULL" and "cancelled".
- **Forecast band vs realised:** realised IS against `[I_lo, I_hi]`.
- **Blotter summary:** number of orders, average IS, refused share.

> **Reading note:** TCA here is biased **low** because replay is open-loop (a simulated order does not move later prices). See [`LIMITATIONS.en.md`](LIMITATIONS.en.md).

### 6.2 Simulated portfolio

Shows **cash (VND)**, **settled**, **unsettled T+2**, **reserves** (cash or shares held for open orders), NAV, weights and concentration measures (HHI, Top-K). The portfolio is fictional (`configs/portfolio_demo.yaml`), not a real account.

### 6.3 Batch evaluation

Results of running simulated orders in bulk (randomly sampled order value and time, fixed seed) to measure the **accuracy of the cost forecast**: MAE, bias, interval coverage, by participation bucket and notional bucket. A cell with n < 20 is marked insufficient; with fewer than 5 sessions the whole table is `PRELIMINARY`.

---

## 7. Risk

**Risk overview** collects at-a-glance views for the risk manager:

- Portfolio weights and **limits** (measured against warn/reject thresholds).
- **Rejected pre-trade orders** (local build only; the public build stores no viewer orders and says so).
- **A/B alerts on current holdings.**
- **Cash and T+2:** how much has settled and how much has not.
- Stress: market shocks of −5/−10/−15% through β, and a liquidity stress (spread ×2).

---

## 8. Operations (local build)

| Module | Use it to |
|---|---|
| **Data quality (DQ)** | Messages received, latency p50/p95/p99, disconnects, gaps, token renewals, issues by type |
| **Pipeline** | Each stage run (ssi, ingest, engine): status, time, hashes, lock status |
| **Method & limits** | A bilingual method page that pulls threshold values straight from configuration |

The status bar always shows: mode (Playback / Real-time), accepted NEO message count, DQ of the selected session, `data_as_of`, the first 8 characters of the config hash, API latency.

---

## 9. Using the API directly

Everything the UI uses is on REST (prefix `/v1`). Examples (replace the address with your API; the public build allows only reads and `POST /v1/pretrade`):

```bash
BASE=http://127.0.0.1:8000

curl -s $BASE/v1/mode                     # run mode
curl -s $BASE/v1/sessions                 # list of sessions
curl -s $BASE/v1/health                   # data health
curl -s $BASE/v1/foreign/2026-11-16       # foreign flow for a session
curl -s $BASE/v1/book/2026-11-16          # order book for a session
curl -s $BASE/v1/dq/2026-11-16            # data quality

# pre-trade: buy 10 bn of VIC at a moment in time (as_of is required, with a timezone)
curl -s -X POST $BASE/v1/pretrade -H 'Content-Type: application/json' \
     -d '{"symbol":"VIC","side":"BUY","notional":10000000000,
          "as_of":"2026-11-16T13:04:03.386+07:00"}'
```

- A bad parameter returns `422 BAD_PARAM` with a vi/en message naming the parameter (it does not echo the value you sent).
- Public build: reads 600/min/IP, computes 30/min/IP; beyond that `429`. A full compute queue returns `503`.
- Full endpoint list: [`PUBLIC_API_AUDIT.md`](PUBLIC_API_AUDIT.md). The pre-trade request body has: `symbol`, `side` (`BUY`/`SELL`), `as_of` (required) and **exactly one** of `notional` or `quantity`; optional `limit`, `rho`, `portfolio`.

---

## 10. Using the command line

| Task | Command |
|---|---|
| Foreign-flow report for a session | `make foreign-report DATE=2026-11-16` |
| Order-book report for a session | `make book-report DATE=2026-11-16` |
| Inspect one book event | `make book-inspect DATE=2026-11-16 EVENT_ID=2464` |
| Data-quality report | `make dq-report DATE=2026-11-16` |
| Pre-trade from the command line | `make pretrade DATE=2026-11-16 NOTIONAL=10000000000 SYMBOL=VIC` |
| Batch TCA evaluation | `make batch-eval DATES="2026-11-16 2026-11-17" N=100 SEED=42` |
| Verify the result locks | `uv run python scripts/verify_locks.py` |

Commands that write to the database (such as `make replay`) should be run only on your own local database.

---

## 11. Reading the quality flags

Flags always appear next to the number. Rule: **when you see a flag, lower your confidence**.

| Flag | Meaning | You should |
|---|---|---|
| `WARMUP_SAME_SESSION` | The baseline contains only same-session data | Use it to pick symbols to examine, not to decide |
| `WARMUP_BASELINE` | Fewer than 5 prior sessions, a pooled baseline is used | Same as above |
| `DEGENERATE_BASELINE` / `INSUFFICIENT_BASELINE` | Baseline too flat / too few points | Ignore z for that slot |
| `SIGMA_FROM_DAILY` / `NO_SIGMA` | Volatility estimated from daily history / unavailable | With `NO_SIGMA` there is no classification |
| `PROVISIONAL` | A whole-day figure is tentative, awaiting SSI | Wait |
| `ROOM_TIGHT` | Foreign room nearly exhausted | An accumulation signal means less |
| `STALE_BOOK_ASOF` | The book may be old at the moment under test | Be careful with the pre-trade result |
| `INDICATIVE_ONLY` | In ATO/ATC; the book is only indicative | Do not rely on depth |
| `VISIBLE_DEPTH_UNRELIABLE` | A PULL just happened on the side to be consumed | Assume less liquidity than displayed |
| `FLAT_PROFILE` | The schedule uses flat volume, not the U-shape | Treat the time estimate as rough |
| `MULTI_DAY` | One session is not enough | See the estimated days |
| `BAND_BREACH_LIKELY` | The expected average price may hit the ceiling/floor | Reduce the order size |
| `PORTFOLIO_MISSING` | No portfolio | Portfolio-dependent checks will REJECT |
| `AMBIGUOUS_EXEC` | A trade interval that cannot be explained | The system books no cancels for that interval |
| `STALE_BOOK` (DQ) | A flickering book was dropped | Nothing to do |
| `CORPORATE_ACTION_REBASE` | SSI rewrote price history | Wait for the re-fetch to finish |

---

## 12. Troubleshooting

| Symptom | Common cause | Fix |
|---|---|---|
| The screen says "API disconnected" | The API is not running or on another port | Run `make api` (port 8000); for the local UI, `npm run dev` already proxies `/v1` to `127.0.0.1:8000` |
| "No data for this session" | The database does not hold that session | Run `make replay DATE=… BRONZE_ROOT=…` on a fresh database, or pick another session |
| Empty session list | A fresh database, not yet replayed | Same as above; check `curl $BASE/v1/sessions` |
| No simulated-order button | You are on the public build | Expected; run locally |
| Cancelling a simulated order is refused | `UC_API_KEY` missing from `.env` | Set a non-empty value, then restart the API and `npm run dev` |
| `422 BAD_PARAM` | A bad parameter (date, symbol, quantity) | Read the message: it names the parameter |
| `429` / `503` | Rate limit exceeded / compute queue full | Wait a few seconds and retry |
| Pre-trade says `UNSUPPORTED_SYMBOL` | The symbol is a future or is not in that day's universe | Choose a VN30 symbol |
| Pre-trade says `INVALID_INPUT` | Both notional and quantity given, quantity not a multiple of 100, or notional ≤ 0 | Fix per the message |
| Local numbers differ from the public build | The sample slice is very short, so many warm-up flags | Use the public build for the full picture |
| `make replay` reports a missing table | The schema was not created in the fresh database | `uv run alembic upgrade head` |

---

## 13. Frequently asked questions

**Does the system place real orders?** No, and no path exists to do so. The source holds no order client and a test blocks every NEO trading path.

**Is this a buy/sell recommendation?** No. It is an academic analysis tool. Every result is an indication with limitations.

**Why are most module A alerts only "Info"?** Because the baseline currently compares with *same-session* history (flag `WARMUP_SAME_SESSION`). When time-of-day baselines from prior sessions are wired in, this will change (and the locked sessions will need re-locking).

**Why does pre-trade give a cost range instead of one number?** Because κ comes from the literature and is not calibrated on the system's own executions. A range tells the truth about the uncertainty.

**Why only 10 sessions of data?** The collector began collecting in mid-November 2026, and market data may not be redistributed; the sessions are locked so the results can be verified.

**Why doesn't a session's data change when I re-run it?** By design: deterministic replay, locked by hashes. If a number does change, `verify_locks` says whether it was the inputs or the logic.

**Can I use the NEO/SSI data in the repo?** The repo holds only small samples for trial runs. Market data belongs to its providers and may not be redistributed.

**I found a bug or have feedback.** Tell the project owner, with the session date, the symbol, and a screenshot *that contains no keys, tokens or server IP address*.
