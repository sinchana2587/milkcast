"""Application configuration loaded from environment variables (12-factor style).

No secrets are hardcoded. In production the application refuses to start with an
insecure JWT secret or wildcard CORS configuration.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- Core -----------------------------------------------------------------
    ENVIRONMENT: Literal["development", "test", "production"] = "development"
    APP_NAME: str = "MILKCAST"
    API_PREFIX: str = "/api/v1"
    LOG_LEVEL: str = "INFO"

    # --- Database ----------------------------------------------------------------
    DATABASE_URL: str = "postgresql+psycopg://milkcast:change-me@localhost:5433/milkcast"
    TEST_DATABASE_URL: str | None = None
    DB_POOL_SIZE: int = 5
    DB_MAX_OVERFLOW: int = 10

    # --- JWT / sessions -------------------------------------------------------------
    JWT_SECRET_KEY: str = ""
    JWT_ALGORITHM: str = "HS256"
    JWT_ISSUER: str = "milkcast"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    PASSWORD_RESET_TOKEN_EXPIRE_MINUTES: int = 30

    # --- Cookies ------------------------------------------------------------------
    REFRESH_COOKIE_NAME: str = "mc_refresh"
    CSRF_COOKIE_NAME: str = "mc_csrf"
    COOKIE_SECURE: bool | None = None  # defaults to True in production
    COOKIE_SAMESITE: Literal["strict", "lax", "none"] = "strict"
    COOKIE_DOMAIN: str | None = None

    # --- URLs / CORS ----------------------------------------------------------------
    FRONTEND_URL: str = "http://localhost:5173"
    BACKEND_URL: str = "http://localhost:8000"
    CORS_ORIGINS: str = "http://localhost:5173"

    # --- Security controls -------------------------------------------------------------
    LOGIN_RATE_LIMIT_PER_MINUTE: int = 10
    SENSITIVE_RATE_LIMIT_PER_MINUTE: int = 5
    MAX_FAILED_LOGINS: int = 5
    ACCOUNT_LOCK_MINUTES: int = 15

    # --- Email (optional) -----------------------------------------------------------
    SMTP_HOST: str | None = None
    SMTP_PORT: int = 587
    SMTP_USERNAME: str | None = None
    SMTP_PASSWORD: str | None = None
    SMTP_FROM: str = "no-reply@milkcast.local"
    SMTP_STARTTLS: bool = True
    DEV_OUTBOX_DIR: str = ".outbox"  # development only: reset e-mails are written here

    @field_validator("ENVIRONMENT", mode="before")
    @classmethod
    def _lower_env(cls, v: str) -> str:
        return (v or "development").lower()

    @model_validator(mode="after")
    def _validate_security(self) -> "Settings":
        if self.ENVIRONMENT == "production":
            if len(self.JWT_SECRET_KEY) < 32 or "change" in self.JWT_SECRET_KEY.lower():
                raise ValueError("JWT_SECRET_KEY must be a strong random value (>= 32 chars) in production")
            if "*" in self.CORS_ORIGINS:
                raise ValueError("Wildcard CORS origins are not permitted in production")
        elif not self.JWT_SECRET_KEY:
            # Development/test convenience only: an ephemeral random key (sessions reset on restart).
            import secrets

            self.JWT_SECRET_KEY = secrets.token_urlsafe(48)
        return self

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def cookie_secure(self) -> bool:
        if self.COOKIE_SECURE is not None:
            return self.COOKIE_SECURE
        return self.ENVIRONMENT == "production"

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT == "production"

    @property
    def email_enabled(self) -> bool:
        return bool(self.SMTP_HOST)


@lru_cache
def get_settings() -> Settings:
    return Settings()
