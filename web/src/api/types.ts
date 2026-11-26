export type Quality =
  | "OK"
  | "DEGRADED"
  | "STALE"
  | "NO_DATA"
  | "FAILED"
  | "PENDING_RERUN";

export type Envelope<T> = {
  data: T;
  data_as_of?: string | null;
  mode?: string;
  source?: string;
  quality?: Quality;
  run_id?: string | null;
  engine_config_hash?: string | null;
  pretrade_config_hash?: string | null;
  stage_hint?: string | null;
  dq_flags?: string[] | null;
  disclaimer?: string;
  next_cursor?: string | null;
};

export type HealthData = {
  db_ok: boolean;
  latest_complete_session?: string | null;
  latest_complete_session_date?: string | null;
  engine_config_hash?: string | null;
  dq_status?: string;
  dq_flags?: string[];
  neo?: {
    last_frame_ts?: string | null;
    frames_today?: number | null;
    disconnects_during_cont?: number | null;
    feed_gap_bars?: number | null;
    token_renewals_today?: number | null;
  };
  ssi?: {
    last_daily_bar_date?: string | null;
    missing_vs_calendar?: number | null;
  };
};
