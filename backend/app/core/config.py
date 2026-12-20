from functools import lru_cache
from typing import List
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

INSECURE_SECRET_MARKERS = (
    "change-in-production",
    "replace-with",
    "replace_with",
    "change_me",
    "secret",
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "PulseOps"
    APP_ENV: str = "development"
    DEBUG: bool = False
    SECRET_KEY: str = "pulseops-dev-secret-key-change-in-production-32chars"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    WS_TICKET_TTL_SECONDS: int = 45
    TELEMETRY_API_KEY: str = ""
    CORS_ORIGINS: str = "http://localhost:5173,http://localhost:3000"
    ENABLE_DEMO_SEED: bool = True

    DATABASE_URL: str = "sqlite:///./pulseops_local.db"
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/1"

    METRIC_COLLECTION_INTERVAL_SECONDS: int = 15
    METRIC_RETENTION_DAYS: int = 30
    CORRELATION_WINDOW_SECONDS: int = 300
    ANOMALY_CONTAMINATION: float = 0.08

    USER_SERVICE_URL: str = "http://localhost:8001"
    ORDER_SERVICE_URL: str = "http://localhost:8002"
    PAYMENT_SERVICE_URL: str = "http://localhost:8003"
    INVENTORY_SERVICE_URL: str = "http://localhost:8004"

    LLM_PROVIDER: str = "fallback"
    LLM_API_KEY: str = ""
    LLM_MODEL: str = "gpt-4o-mini"
    LLM_BASE_URL: str = ""

    @model_validator(mode="after")
    def validate_production_config(self) -> "Settings":
        if self.APP_ENV.lower() == "production":
            key_lower = self.SECRET_KEY.lower()
            if len(self.SECRET_KEY) < 32 or any(m in key_lower for m in INSECURE_SECRET_MARKERS):
                raise ValueError(
                    "SECRET_KEY must be set to a secure random value (>= 32 chars) in production."
                )
            if "CHANGE_ME" in self.DATABASE_URL or "pulseops_dev_password" in self.DATABASE_URL:
                raise ValueError(
                    "DATABASE_URL must not use placeholder or development credentials in production."
                )
            if self.DEBUG:
                raise ValueError("DEBUG must be false in production.")
            tel_lower = self.TELEMETRY_API_KEY.lower()
            if len(self.TELEMETRY_API_KEY) < 24 or any(m in tel_lower for m in INSECURE_SECRET_MARKERS):
                raise ValueError(
                    "TELEMETRY_API_KEY must be set to a secure random value (>= 24 chars) in production."
                )
        return self

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
