"""Configuration classes.

``create_app(config_class=...)`` accepts an override so tests can inject
``TestConfig`` without touching the environment. This is half the reason the
application-factory pattern exists: configuration is a constructor argument,
not a global import side effect.
"""
from __future__ import annotations

import os
from datetime import timedelta


def _bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).lower() in {"1", "true", "yes", "on"}


class Config:
    """Base config. Reads from the environment (12-factor)."""

    SECRET_KEY = os.getenv("SECRET_KEY", "change-me")

    # --- SQLAlchemy ---
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL", "postgresql+psycopg://ledger:ledger@localhost:5432/ledger"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True, "pool_size": 10, "max_overflow": 20}

    # Least-privilege connection for the LLM SQL tool (Phase 8).
    DATABASE_URL_READONLY = os.getenv("DATABASE_URL_READONLY", SQLALCHEMY_DATABASE_URI)

    # --- JWT ---
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "change-me-too")
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(hours=1)
    # Only accept tokens from the Authorization header — no cookies/query strings,
    # which sidesteps CSRF on the token itself.
    JWT_TOKEN_LOCATION = ["headers"]
    JWT_HEADER_TYPE = "Bearer"

    # --- Redis / message bus ---
    REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    EVENT_STREAM = os.getenv("EVENT_STREAM", "events_stream")
    PROJECTION_GROUP = os.getenv("PROJECTION_GROUP", "ledgerline-projections")
    SAGA_GROUP = os.getenv("SAGA_GROUP", "ledgerline-sagas")

    # --- Event sourcing knobs ---
    SNAPSHOT_EVERY = int(os.getenv("SNAPSHOT_EVERY", "100"))
    IDEMPOTENCY_TTL_HOURS = int(os.getenv("IDEMPOTENCY_TTL_HOURS", "24"))

    # --- Domain policy thresholds (passed into the pure domain at the edge) ---
    LARGE_WITHDRAWAL_THRESHOLD = os.getenv("LARGE_WITHDRAWAL_THRESHOLD", "50000")
    RAPID_TRANSFER_WINDOW_SECONDS = int(os.getenv("RAPID_TRANSFER_WINDOW_SECONDS", "60"))
    RAPID_TRANSFER_COUNT = int(os.getenv("RAPID_TRANSFER_COUNT", "5"))
    # Per-currency large-withdrawal thresholds (₹50,000 ≠ $50,000). Falls back to
    # LARGE_WITHDRAWAL_THRESHOLD for any currency not listed.
    SUSPICIOUS_THRESHOLD_INR = os.getenv("SUSPICIOUS_THRESHOLD_INR", "50000")
    SUSPICIOUS_THRESHOLD_USD = os.getenv("SUSPICIOUS_THRESHOLD_USD", "600")
    SUSPICIOUS_THRESHOLD_EUR = os.getenv("SUSPICIOUS_THRESHOLD_EUR", "550")
    SUSPICIOUS_THRESHOLD_GBP = os.getenv("SUSPICIOUS_THRESHOLD_GBP", "500")

    # --- FX ---
    FX_RATES_PATH = os.getenv("FX_RATES_PATH", "fx_rates.yaml")

    # --- Cards ---
    CARD_HOLD_DAYS = int(os.getenv("CARD_HOLD_DAYS", "7"))
    CARD_MAX_SETTLE_OVER_PCT = os.getenv("CARD_MAX_SETTLE_OVER_PCT", "0.25")

    # --- Scheduler ---
    SCHEDULER_POLL_INTERVAL_MS = int(os.getenv("SCHEDULER_POLL_INTERVAL_MS", "1000"))

    # --- LLM extension ---
    LLM_PROVIDER = os.getenv("LLM_PROVIDER", "anthropic")
    ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
    ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-opus-4-8")
    AI_MAX_ITERATIONS = int(os.getenv("AI_MAX_ITERATIONS", "4"))
    AI_SQL_ROW_LIMIT = int(os.getenv("AI_SQL_ROW_LIMIT", "200"))
    AI_SQL_TIMEOUT_MS = int(os.getenv("AI_SQL_TIMEOUT_MS", "2000"))

    # --- Misc ---
    RATELIMIT_STORAGE_URI = REDIS_URL
    CORS_ORIGINS = os.getenv("CORS_ORIGINS", "*")
    JSON_SORT_KEYS = False
    TESTING = False
    DEBUG = False


class DevelopmentConfig(Config):
    DEBUG = True


class TestConfig(Config):
    TESTING = True
    DEBUG = True
    # Integration tests override DATABASE_URL via testcontainers; the default
    # here keeps unit/app tests honest about needing an explicit URL.
    SQLALCHEMY_DATABASE_URI = os.getenv("TEST_DATABASE_URL", Config.SQLALCHEMY_DATABASE_URI)
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(minutes=5)
    RATELIMIT_ENABLED = False


class ProductionConfig(Config):
    DEBUG = False

    @classmethod
    def validate(cls) -> None:
        weak = {"change-me", "change-me-too", ""}
        if cls.SECRET_KEY in weak or cls.JWT_SECRET_KEY in weak:
            raise RuntimeError("Refusing to boot production with default secrets")


_BY_NAME = {
    "development": DevelopmentConfig,
    "testing": TestConfig,
    "production": ProductionConfig,
}


def resolve_config(name: str | None = None) -> type[Config]:
    """Map FLASK_ENV → config class. Defaults to development."""
    env = (name or os.getenv("FLASK_ENV", "development")).lower()
    return _BY_NAME.get(env, DevelopmentConfig)


WEAK_SECRETS = {"change-me", "change-me-too", ""}


def validate_production(config) -> None:
    """Fail fast at boot if a production deployment still uses default secrets."""
    weak = [key for key in ("SECRET_KEY", "JWT_SECRET_KEY") if config.get(key) in WEAK_SECRETS]
    if weak:
        raise RuntimeError(
            "Refusing to start: default/empty secrets in production: " + ", ".join(weak)
        )
