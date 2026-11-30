-- ops tables of the public database. The read API queries them and would fail without
-- them. Hand-written from docs/schema.sql: pg_dump never touches ops. Rows come only
-- from ops_export.py (allowlisted columns); ops.conn_event stays empty.
-- Differences from schema.sql: audit_log.ts, dq_issue.detected_at and
-- stage_run.started_at are not exported, so they are nullable with no default.
-- A default of now() would show the restore time as if it were the event time.
CREATE TABLE ops.audit_log (
    log_id BIGSERIAL PRIMARY KEY, ts TIMESTAMPTZ, actor TEXT NOT NULL DEFAULT 'SYSTEM',
    action TEXT NOT NULL, entity TEXT, entity_id TEXT, before_state JSONB, after_state JSONB
);
CREATE TABLE ops.dq_issue (
    issue_id BIGSERIAL PRIMARY KEY, detected_at TIMESTAMPTZ,
    data_ts TIMESTAMPTZ, session_date DATE NOT NULL, provider TEXT, symbol TEXT,
    issue_type TEXT NOT NULL,
    severity TEXT NOT NULL CHECK (severity IN ('INFO','WARN','ERROR')),
    details JSONB, run_id TEXT,
    source TEXT NOT NULL DEFAULT 'pipeline'
);
CREATE INDEX ix_dq_day ON ops.dq_issue (session_date, issue_type);
CREATE TABLE ops.stage_run (
    session_date DATE NOT NULL,
    stage TEXT NOT NULL CHECK (stage IN ('ssi', 'ingest', 'engine')),
    input_fingerprint TEXT NOT NULL,
    output_hashes JSONB NOT NULL DEFAULT '{}'::jsonb,
    status TEXT NOT NULL CHECK (status IN ('ok', 'error', 'skipped', 'running')),
    started_at TIMESTAMPTZ,
    finished_at TIMESTAMPTZ,
    PRIMARY KEY (session_date, stage)
);
CREATE TABLE ops.conn_event (
    ts TIMESTAMPTZ NOT NULL, provider TEXT NOT NULL, event TEXT NOT NULL, details JSONB
);
