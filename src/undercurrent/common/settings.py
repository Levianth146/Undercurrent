"""Application settings from environment (pydantic-settings)."""

from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    app_mode: str = Field(default="REPLAY", alias="APP_MODE")
    tz: str = Field(default="Asia/Ho_Chi_Minh", alias="TZ")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    neo_auth_url: str = Field(
        default="https://external.vpbanks.com.vn/auth/token", alias="NEO_AUTH_URL"
    )
    neo_base_url: str = Field(
        default="https://neoapi.vpbanks.com.vn/neo-api", alias="NEO_BASE_URL"
    )
    neo_ws_host: str = Field(default="neoapi.vpbanks.com.vn", alias="NEO_WS_HOST")
    neo_ws_path: str = Field(default="/stock-stream/broker", alias="NEO_WS_PATH")
    neo_username: str = Field(default="", alias="NEO_USERNAME")
    neo_password: str = Field(default="", alias="NEO_PASSWORD")
    neo_device_id: str = Field(default="undercurrent-collector", alias="NEO_DEVICE_ID")
    neo_rate_limit_rps: float = Field(default=4.0, alias="NEO_RATE_LIMIT_RPS")
    neo_sub_batch_size: int = Field(default=10, alias="NEO_SUB_BATCH_SIZE")
    neo_token_refresh_lead_sec: int = Field(default=900, alias="NEO_TOKEN_REFRESH_LEAD_SEC")
    neo_origin: str = Field(default="https://neoinvest.vpbanks.com.vn", alias="NEO_ORIGIN")

    database_url: str = Field(
        default="postgresql+psycopg://undercurrent:change_me@127.0.0.1:5432/undercurrent",
        alias="DATABASE_URL",
    )
    bronze_dir: str = Field(default="./bronze", alias="BRONZE_DIR")
    dq_report_dir: str = Field(default="reports/dq", alias="DQ_REPORT_DIR")
    neo_avro_schema_config: str = Field(
        default="configs/neo_avro_schema.yaml", alias="NEO_AVRO_SCHEMA_CONFIG"
    )
    collector_health_path: str = Field(
        default="./var/collector_health.json", alias="COLLECTOR_HEALTH_PATH"
    )
    universe_config: str = Field(default="configs/universe.yaml", alias="UNIVERSE_CONFIG")
    neo_type_ids_config: str = Field(
        default="configs/neo_type_ids.yaml", alias="NEO_TYPE_IDS_CONFIG"
    )
    market_rules_config: str = Field(
        default="configs/market_rules.yaml", alias="MARKET_RULES_CONFIG"
    )
    analytics_config: str = Field(
        default="configs/analytics.yaml", alias="ANALYTICS_CONFIG"
    )
    replay_speed: int = Field(default=0, alias="REPLAY_SPEED")
    coverage_window_sec: int = Field(default=60, alias="COVERAGE_WINDOW_SEC")
    stall_threshold_sec: int = Field(default=60, alias="STALL_THRESHOLD_SEC")
    futures_rest_poll_sec: float = Field(default=5.0, alias="FUTURES_REST_POLL_SEC")
    futures_oi_poll_sec: float = Field(default=300.0, alias="FUTURES_OI_POLL_SEC")

    ssi_client_id: str = Field(default="", alias="SSI_CLIENT_ID")
    ssi_api_key: str = Field(default="", alias="SSI_API_KEY")
    ssi_api_secret: str = Field(default="", alias="SSI_API_SECRET")
    ssi_private_key: str = Field(default="", alias="SSI_PRIVATE_KEY")
    ssi_token_cache: str = Field(
        default="~/.undercurrent/ssi_token.json", alias="SSI_TOKEN_CACHE"
    )
    ssi_report_dir: str = Field(default="reports/ssi", alias="SSI_REPORT_DIR")

    uc_api_host: str = Field(default="127.0.0.1", alias="UC_API_HOST")
    uc_api_port: int = Field(default=8000, alias="UC_API_PORT")
    uc_api_key: str = Field(default="", alias="UC_API_KEY")
    uc_cors_origin: str = Field(default="", alias="UC_CORS_ORIGIN")
    uc_web_dist: str = Field(default="web/dist", alias="UC_WEB_DIST")
    # Public deployment: writes refused, Ops hidden, per-IP limits (api/public_mode.py).
    public_readonly: bool = Field(default=False, alias="PUBLIC_READONLY")
    uc_rate_read_per_min: float = Field(default=600.0, gt=0, alias="UC_RATE_READ_PER_MIN")
    uc_rate_compute_per_min: float = Field(
        default=30.0, gt=0, alias="UC_RATE_COMPUTE_PER_MIN"
    )

    # Sentry (F010) — empty DSN disables. Never put real DSNs in the repo.
    sentry_dsn_api: str = Field(default="", alias="SENTRY_DSN_API")
    sentry_dsn_cycle: str = Field(default="", alias="SENTRY_DSN_CYCLE")
    sentry_dsn_collector: str = Field(default="", alias="SENTRY_DSN_COLLECTOR")
    sentry_environment: str = Field(default="dev", alias="SENTRY_ENVIRONMENT")
    sentry_release: str = Field(default="", alias="SENTRY_RELEASE")


def get_settings() -> Settings:
    return Settings()
