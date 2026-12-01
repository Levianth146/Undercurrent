-- Undercurrent — reference schema (TimescaleDB on PostgreSQL 16)
-- Source of truth for the first Alembic migration. Keep in sync with docs/DATA_DICTIONARY.md.
-- Conventions: timestamptz everywhere (absolute instants); session_date is the Asia/Ho_Chi_Minh date.
-- Prices: VND NUMERIC(18,2). Quantities: BIGINT shares. Values: NUMERIC(22,2) VND.
-- Bronze (raw messages) lives in files: bronze/YYYY-MM-DD/{NEO,SSI}/{topic}-HH.jsonl.zst

CREATE EXTENSION IF NOT EXISTS timescaledb;

CREATE SCHEMA IF NOT EXISTS ref;
CREATE SCHEMA IF NOT EXISTS mkt;
CREATE SCHEMA IF NOT EXISTS flow;
CREATE SCHEMA IF NOT EXISTS deriv;
CREATE SCHEMA IF NOT EXISTS analytics;
CREATE SCHEMA IF NOT EXISTS exec;
CREATE SCHEMA IF NOT EXISTS risk;
CREATE SCHEMA IF NOT EXISTS ops;

-- ───────────────────────── reference ─────────────────────────
CREATE TABLE ref.instrument (
    symbol           TEXT PRIMARY KEY,                 -- canonical, e.g. FPT, VN30F2612, VN30
    exchange         TEXT NOT NULL CHECK (exchange IN ('HOSE','HNX','UPCOM','HNX_DERIV','INDEX')),
    instrument_type  TEXT NOT NULL CHECK (instrument_type IN ('EQUITY','INDEX','FUTURE')),
    name             TEXT,
    lot_size         INT  NOT NULL DEFAULT 100,
    in_universe      BOOLEAN NOT NULL DEFAULT TRUE,
    meta             JSONB NOT NULL DEFAULT '{}'::jsonb,
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE ref.provider_symbol (
    provider         TEXT NOT NULL CHECK (provider IN ('NEO','SSI')),
    provider_symbol  TEXT NOT NULL,
    symbol           TEXT NOT NULL REFERENCES ref.instrument(symbol),
    PRIMARY KEY (provider, provider_symbol)
);

CREATE TABLE ref.trading_calendar (
    session_date     DATE PRIMARY KEY,
    is_trading_day   BOOLEAN NOT NULL,
    note             TEXT
);

-- daily history backfilled from SSI (baselines: ADV20, sigma_d, beta, daily foreign NFV)
CREATE TABLE ref.daily_bar (
    symbol           TEXT NOT NULL REFERENCES ref.instrument(symbol),
    session_date     DATE NOT NULL,
    provider         TEXT NOT NULL DEFAULT 'SSI',
    open_px NUMERIC(18,2), high_px NUMERIC(18,2), low_px NUMERIC(18,2), close_px NUMERIC(18,2),
    volume           BIGINT,
    value_vnd        NUMERIC(22,2),
    foreign_buy_val  NUMERIC(22,2),                  -- equities: SSI total_foreign_buy; indexes: NULL (0 on wire = unknown)
    foreign_sell_val NUMERIC(22,2),                  -- equities: SSI total_foreign_sell; indexes: NULL
    foreign_net_val  NUMERIC(22,2),                  -- equities: buy-sell; indexes: SSI net_purchases_foreign_value
    meta             JSONB,                          -- provider extras (e.g. SSI index prop-trading fields)
    fetched_at       TIMESTAMPTZ,                    -- provider fetch time (bronze recv_ts); older fetches never overwrite
    PRIMARY KEY (symbol, session_date, provider)
);

-- ───────────────────────── silver: market data ─────────────────────────
CREATE TABLE mkt.quote_snapshot (
    exchange_ts      TIMESTAMPTZ NOT NULL,
    symbol           TEXT        NOT NULL,
    provider         TEXT        NOT NULL,
    recv_ts          TIMESTAMPTZ NOT NULL,
    session_date     DATE        NOT NULL,
    phase            TEXT        NOT NULL,             -- ATO, CONT_AM, BREAK, CONT_PM, ATC, PT, CLOSED
    ts_source        TEXT        NOT NULL CHECK (ts_source IN ('RECV','EXCHANGE')),
    payload_hash     BYTEA       NOT NULL,             -- sha256 of canonical raw payload
    bronze_ref       TEXT,                             -- file:seq for lineage
    last_px NUMERIC(18,2), last_vol BIGINT,
    cum_vol BIGINT, cum_val NUMERIC(22,2),
    open_px NUMERIC(18,2), high_px NUMERIC(18,2), low_px NUMERIC(18,2),
    ref_px NUMERIC(18,2), ceil_px NUMERIC(18,2), floor_px NUMERIC(18,2),
    bid_px_1 NUMERIC(18,2), bid_qty_1 BIGINT, bid_px_2 NUMERIC(18,2), bid_qty_2 BIGINT, bid_px_3 NUMERIC(18,2), bid_qty_3 BIGINT,
    ask_px_1 NUMERIC(18,2), ask_qty_1 BIGINT, ask_px_2 NUMERIC(18,2), ask_qty_2 BIGINT, ask_px_3 NUMERIC(18,2), ask_qty_3 BIGINT,
    quality_flags    TEXT[] NOT NULL DEFAULT '{}'
);
SELECT create_hypertable('mkt.quote_snapshot', 'exchange_ts', chunk_time_interval => INTERVAL '1 day');
CREATE UNIQUE INDEX uq_quote_dedup ON mkt.quote_snapshot (provider, symbol, exchange_ts, payload_hash);
CREATE INDEX ix_quote_sym_ts ON mkt.quote_snapshot (symbol, exchange_ts DESC);
-- session_date is not the partition column: without this, day queries read every chunk.
CREATE INDEX ix_quote_day_cover ON mkt.quote_snapshot (session_date, symbol, exchange_ts)
    INCLUDE (recv_ts, ts_source);

CREATE TABLE flow.foreign_snapshot (
    exchange_ts      TIMESTAMPTZ NOT NULL,
    symbol           TEXT        NOT NULL,
    provider         TEXT        NOT NULL,
    recv_ts          TIMESTAMPTZ NOT NULL,
    session_date     DATE        NOT NULL,
    ts_source        TEXT        NOT NULL CHECK (ts_source IN ('RECV','EXCHANGE')),
    payload_hash     BYTEA       NOT NULL,
    bronze_ref       TEXT,
    cum_buy_vol BIGINT, cum_sell_vol BIGINT,           -- intraday cumulative
    cum_buy_val NUMERIC(22,2), cum_sell_val NUMERIC(22,2),
    room_remaining BIGINT, room_total BIGINT,
    quality_flags    TEXT[] NOT NULL DEFAULT '{}'
);
SELECT create_hypertable('flow.foreign_snapshot', 'exchange_ts', chunk_time_interval => INTERVAL '1 day');
CREATE UNIQUE INDEX uq_foreign_dedup ON flow.foreign_snapshot (provider, symbol, exchange_ts, payload_hash);

CREATE TABLE mkt.index_snapshot (
    exchange_ts TIMESTAMPTZ NOT NULL, symbol TEXT NOT NULL, provider TEXT NOT NULL,
    recv_ts TIMESTAMPTZ NOT NULL, session_date DATE NOT NULL,
    ts_source TEXT NOT NULL CHECK (ts_source IN ('RECV','EXCHANGE')),
    payload_hash BYTEA NOT NULL, bronze_ref TEXT,
    index_value NUMERIC(14,4), change_pct NUMERIC(10,6), cum_vol BIGINT, cum_val NUMERIC(22,2),
    advances INT, declines INT, unchanged INT, ceilings INT, floors INT, session_state TEXT,
    quality_flags TEXT[] NOT NULL DEFAULT '{}'
);
SELECT create_hypertable('mkt.index_snapshot', 'exchange_ts', chunk_time_interval => INTERVAL '1 day');
CREATE UNIQUE INDEX uq_index_dedup ON mkt.index_snapshot (provider, symbol, exchange_ts, payload_hash);

CREATE TABLE deriv.future_snapshot (
    exchange_ts TIMESTAMPTZ NOT NULL, symbol TEXT NOT NULL, provider TEXT NOT NULL,
    recv_ts TIMESTAMPTZ NOT NULL, session_date DATE NOT NULL,
    ts_source TEXT NOT NULL CHECK (ts_source IN ('RECV','EXCHANGE')),
    payload_hash BYTEA NOT NULL, bronze_ref TEXT,
    underlying TEXT, last_px NUMERIC(12,2), cum_vol BIGINT, cum_val NUMERIC(22,2),
    open_interest BIGINT,
    bid_px_1 NUMERIC(12,2), bid_qty_1 BIGINT, ask_px_1 NUMERIC(12,2), ask_qty_1 BIGINT,
    quality_flags TEXT[] NOT NULL DEFAULT '{}'
);
SELECT create_hypertable('deriv.future_snapshot', 'exchange_ts', chunk_time_interval => INTERVAL '1 day');
CREATE UNIQUE INDEX uq_future_dedup ON deriv.future_snapshot (provider, symbol, exchange_ts, payload_hash);
-- session_date is not the partition column: without this, day queries read every chunk.
CREATE INDEX ix_future_day_cover ON deriv.future_snapshot (session_date, symbol, exchange_ts)
    INCLUDE (last_px);

-- ───────────────────────── gold: bars, metrics, alerts ─────────────────────────
CREATE TABLE analytics.bar (
    bar_end          TIMESTAMPTZ NOT NULL,
    symbol           TEXT NOT NULL,
    bar_sec          SMALLINT NOT NULL CHECK (bar_sec IN (15, 60)),
    session_date     DATE NOT NULL,
    slot             SMALLINT NOT NULL,
    config_hash      TEXT NOT NULL,                 -- F003: partition for replace coexistence
    last_px NUMERIC(18,2), mid_px NUMERIC(18,2),
    vol BIGINT, val NUMERIC(22,2),
    f_buy_val NUMERIC(22,2), f_sell_val NUMERIC(22,2),
    spread_ticks_twa DOUBLE PRECISION, depth_bid_vnd_twa DOUBLE PRECISION, depth_ask_vnd_twa DOUBLE PRECISION,
    obi_twa DOUBLE PRECISION, wobi_twa DOUBLE PRECISION, ofi BIGINT,
    cancel_bid BIGINT, cancel_ask BIGINT, exec_bid BIGINT, exec_ask BIGINT,
    open_interest    BIGINT,                        -- futures as-of OI; NULL for equities / unknown
    n_snapshots INT NOT NULL,
    quality_flags TEXT[] NOT NULL DEFAULT '{}',
    PRIMARY KEY (symbol, bar_sec, bar_end, config_hash)
);
CREATE INDEX ix_bar_session_config ON analytics.bar (session_date, config_hash);
CREATE INDEX ix_bar_symbol_slot ON analytics.bar (symbol, session_date, slot, bar_sec);
SELECT create_hypertable('analytics.bar', 'bar_end', chunk_time_interval => INTERVAL '7 days');

-- long-format metric store (zA, zCR, CUSUM, percentiles…)
CREATE TABLE analytics.metric (
    ts TIMESTAMPTZ NOT NULL, symbol TEXT NOT NULL, name TEXT NOT NULL,
    value DOUBLE PRECISION, session_date DATE NOT NULL, details JSONB,
    config_hash TEXT NOT NULL,                       -- F004: replace partition (like bars)
    PRIMARY KEY (symbol, name, ts, config_hash)
);
CREATE INDEX ix_metric_session_config ON analytics.metric (session_date, config_hash);
CREATE INDEX ix_metric_ranking_slot
    ON analytics.metric (session_date, config_hash, name, symbol, ts DESC)
    WHERE name IN ('A.cusum_pos', 'A.cusum_neg', 'A.z');
SELECT create_hypertable('analytics.metric', 'ts', chunk_time_interval => INTERVAL '7 days');

CREATE TABLE analytics.book_event (               -- pull/sweep events (FORMULAS §B8, §B9)
    event_id BIGSERIAL, ts TIMESTAMPTZ NOT NULL, symbol TEXT NOT NULL, kind TEXT NOT NULL,
    side TEXT CHECK (side IN ('BID','ASK')), price NUMERIC(18,2), qty BIGINT, details JSONB,
    session_date DATE NOT NULL,                    -- F005: replace partition
    config_hash TEXT NOT NULL,
    run_id TEXT NOT NULL,
    PRIMARY KEY (ts, event_id)
);
CREATE INDEX ix_book_event_session_config
    ON analytics.book_event (session_date, config_hash, run_id);
SELECT create_hypertable('analytics.book_event', 'ts', chunk_time_interval => INTERVAL '7 days');

CREATE TABLE analytics.alert (
    alert_id BIGSERIAL PRIMARY KEY,
    ts TIMESTAMPTZ NOT NULL,                       -- data time that triggered it
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    session_date DATE NOT NULL, symbol TEXT NOT NULL,
    module TEXT NOT NULL CHECK (module IN ('A','B','DQ','RISK')),
    alert_type TEXT NOT NULL,                      -- STEALTH_ACCUMULATION, LIQUIDITY_TRAP, ...
    severity TEXT NOT NULL CHECK (severity IN ('INFO','WARN','HIGH')),
    explanation JSONB NOT NULL,                    -- values, thresholds, confirmations, source
    run_id TEXT NOT NULL,                          -- engine run (LIVE-… / REPLAY-…)
    config_hash TEXT NOT NULL,                     -- F004: replace partition (like bars)
    ended_at TIMESTAMPTZ,                          -- F004: class clear / spike point
    parent_alert_id BIGINT REFERENCES analytics.alert(alert_id),
    side TEXT CHECK (side IS NULL OR side IN ('BID','ASK')),  -- F005: Module B traps
    UNIQUE NULLS NOT DISTINCT (run_id, symbol, alert_type, side, ts, config_hash)
);
CREATE INDEX ix_alert_day ON analytics.alert (session_date, module, severity);
CREATE INDEX ix_alert_session_config ON analytics.alert (session_date, config_hash);

-- ───────────────────────── risk & execution (simulated) ─────────────────────────
CREATE TABLE risk.portfolio (
    portfolio_id BIGSERIAL PRIMARY KEY, code TEXT UNIQUE NOT NULL, name TEXT,
    cash_vnd NUMERIC(22,2) NOT NULL DEFAULT 0, created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE risk.position (
    portfolio_id BIGINT REFERENCES risk.portfolio, symbol TEXT REFERENCES ref.instrument,
    qty BIGINT NOT NULL, qty_settled BIGINT NOT NULL, avg_px NUMERIC(18,2) NOT NULL,
    PRIMARY KEY (portfolio_id, symbol)
);
CREATE TABLE risk.portfolio_snapshot (
    ts TIMESTAMPTZ NOT NULL, portfolio_id BIGINT NOT NULL, nav NUMERIC(22,2), hhi DOUBLE PRECISION,
    top1 DOUBLE PRECISION, top3 DOUBLE PRECISION, max_liq_days DOUBLE PRECISION, details JSONB,
    PRIMARY KEY (portfolio_id, ts)
);

CREATE TABLE exec.sim_order (
    order_id BIGSERIAL PRIMARY KEY,
    portfolio_id BIGINT REFERENCES risk.portfolio,
    symbol TEXT NOT NULL REFERENCES ref.instrument, side TEXT NOT NULL CHECK (side IN ('BUY','SELL')),
    qty BIGINT NOT NULL CHECK (qty > 0 AND qty % 100 = 0),
    limit_px NUMERIC(18,2), participation DOUBLE PRECISION NOT NULL DEFAULT 0.10,
    decision_ts TIMESTAMPTZ NOT NULL, arrival_ts TIMESTAMPTZ NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('REJECTED','WORKING','FILLED','PARTIAL_EOD','CANCELLED')),
    pretrade JSONB NOT NULL,                       -- full FORMULAS §C7 output (forecast)
    tca JSONB,                                     -- FORMULAS §S3 when done
    run_id TEXT NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    is_simulated BOOLEAN NOT NULL DEFAULT TRUE CHECK (is_simulated),
    research_mode BOOLEAN NOT NULL DEFAULT FALSE,
    gate_overall TEXT NULL,
    reserve_cash_vnd NUMERIC(22,2) NULL,
    reserve_qty BIGINT NULL,
    notes TEXT NULL
);
CREATE TABLE exec.sim_fill (
    fill_id BIGSERIAL PRIMARY KEY, order_id BIGINT NOT NULL REFERENCES exec.sim_order,
    ts TIMESTAMPTZ NOT NULL, px NUMERIC(18,2) NOT NULL, qty BIGINT NOT NULL, fee_vnd NUMERIC(18,2) NOT NULL,
    config_hash TEXT NOT NULL DEFAULT ''   -- F007 REPLAY replace partition (order_id, config_hash) like bars
);
CREATE INDEX ix_sim_fill_order_config ON exec.sim_fill (order_id, config_hash);

-- ───────────────────────── ops ─────────────────────────
CREATE TABLE ops.dq_issue (
    issue_id BIGSERIAL PRIMARY KEY, detected_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    data_ts TIMESTAMPTZ, session_date DATE NOT NULL, provider TEXT, symbol TEXT,
    issue_type TEXT NOT NULL,   -- DUPLICATE, GAP, STALE, OUT_OF_ORDER, LATE, MALFORMED, UNIT_SUSPECT,
                                -- CUM_RESET, CROSSED_OR_LOCKED_BOOK, OFF_TICK, BAND_MISMATCH, WS_DISCONNECT,
                                -- AUTH_EXPIRED, RATE_LIMITED, RECON_MISMATCH, CORPORATE_ACTION_REBASE
    severity TEXT NOT NULL CHECK (severity IN ('INFO','WARN','ERROR')),
    details JSONB, run_id TEXT,
    source TEXT NOT NULL DEFAULT 'pipeline'  -- F003: 'aggregate' upsert vs 'frame' append
);
CREATE INDEX ix_dq_day ON ops.dq_issue (session_date, issue_type);
-- Natural key: re-ingest upserts replace details/count (NULLS NOT DISTINCT, PG16)
CREATE UNIQUE INDEX uq_dq_issue_natural
    ON ops.dq_issue (session_date, issue_type, symbol, source) NULLS NOT DISTINCT;

CREATE TABLE ops.conn_event (
    ts TIMESTAMPTZ NOT NULL, provider TEXT NOT NULL, event TEXT NOT NULL, details JSONB
);
CREATE TABLE ops.recon_result (
    session_date DATE NOT NULL, symbol TEXT NOT NULL, field TEXT NOT NULL,
    neo_value NUMERIC, ssi_value NUMERIC, dev_rel DOUBLE PRECISION, tolerance DOUBLE PRECISION,
    status TEXT NOT NULL CHECK (status IN ('MATCH','WITHIN_TOL','MISMATCH','MISSING')),
    PRIMARY KEY (session_date, symbol, field)
);
CREATE TABLE ops.engine_state (
    run_id TEXT PRIMARY KEY, mode TEXT NOT NULL CHECK (mode IN ('LIVE','REPLAY')),
    clock_ts TIMESTAMPTZ, started_at TIMESTAMPTZ NOT NULL DEFAULT now(), heartbeat_at TIMESTAMPTZ,
    status TEXT NOT NULL, details JSONB
);
CREATE TABLE ops.audit_log (
    log_id BIGSERIAL PRIMARY KEY, ts TIMESTAMPTZ NOT NULL DEFAULT now(), actor TEXT NOT NULL DEFAULT 'SYSTEM',
    action TEXT NOT NULL, entity TEXT, entity_id TEXT, before_state JSONB, after_state JSONB
);
CREATE TABLE ops.stage_run (
    session_date DATE NOT NULL,
    stage TEXT NOT NULL CHECK (stage IN ('ssi', 'ingest', 'engine')),
    input_fingerprint TEXT NOT NULL,
    output_hashes JSONB NOT NULL DEFAULT '{}'::jsonb,
    status TEXT NOT NULL CHECK (status IN ('ok', 'error', 'skipped', 'running')),
    started_at TIMESTAMPTZ NOT NULL,
    finished_at TIMESTAMPTZ,
    PRIMARY KEY (session_date, stage)
);
