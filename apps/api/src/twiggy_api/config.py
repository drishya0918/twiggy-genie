"""Typed application settings, loaded from the environment (and `.env` in development)."""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Literal

from pydantic import Field, HttpUrl, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: Literal["development", "test", "production"] = "development"
    database_url: str = "postgresql+asyncpg://twiggy:twiggy@localhost:5432/twiggy"
    db_pool_size: int = 10
    db_echo: bool = False

    jwt_secret: SecretStr = SecretStr("dev-only-jwt-secret-change-me")
    confirm_hmac_secret: SecretStr = SecretStr("dev-only-confirm-secret-change-me")
    access_token_ttl_seconds: int = 900
    refresh_token_ttl_seconds: int = 14 * 24 * 3600

    high_value_threshold_inr: int = 2000
    confirmation_ttl_seconds: int = 300

    # Simulated minutes per real minute: at 10, a 30-minute delivery takes 3 minutes.
    sim_speed: float = Field(default=10.0, gt=0)

    public_url: str = "http://localhost:8000"
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])

    # Genie. An empty key turns the chat off; everything else keeps working.
    llm_base_url: str = "https://openrouter.ai/api/v1"
    llm_api_key: SecretStr = SecretStr("")
    llm_model: str = "openai/gpt-oss-120b"
    quarantine_model: str = "openai/gpt-oss-20b"
    # Takes over when the main model's providers are down. Scored the same in our evals.
    llm_backup_model: str = "openai/gpt-6-luna"
    # Spending limits. Sign-up is public, so a per-user cap alone would not be enough.
    genie_daily_budget_usd: float = Field(default=0.25, ge=0)
    genie_user_daily_budget_usd: float = Field(default=0.05, ge=0)
    mcp_internal_url: str = "http://127.0.0.1:8000/mcp/extended"

    rate_limit_enabled: bool = True
    rate_limit_per_minute: int = Field(default=240, gt=0)
    rate_limit_burst: int = Field(default=60, gt=0)
    rate_limit_ip_per_minute: int = Field(default=1200, gt=0)
    rate_limit_ip_burst: int = Field(default=300, gt=0)
    rate_limit_auth_per_minute: int = Field(default=20, gt=0)
    rate_limit_auth_burst: int = Field(default=10, gt=0)
    rate_limit_eval_per_minute: int = Field(default=120, gt=0)
    rate_limit_eval_burst: int = Field(default=60, gt=0)

    @field_validator("cors_origins")
    @classmethod
    def _validate_cors_origins(cls, origins: list[str]) -> list[str]:
        for index, origin in enumerate(origins):
            error = (
                f"CORS_ORIGINS[{index}] must be an exact HTTPS origin without wildcards, "
                "credentials, path, trailing slash, query or fragment. "
                "HTTP is allowed only for localhost and 127.0.0.1."
            )
            if not re.fullmatch(
                r"(?:https://(?:[\w.-]+|\[[\da-fA-F:]+\])|http://(?:localhost|127\.0\.0\.1))"
                r"(?::\d+)?",
                origin,
                re.ASCII,
            ):
                raise ValueError(error)
            try:
                HttpUrl(origin)  # Validate the host and port without normalizing the allowlist.
            except ValueError as exc:
                raise ValueError(error) from exc
        return origins

    @model_validator(mode="after")
    def _no_dev_secrets_in_production(self) -> Settings:
        if self.app_env == "production":
            for name in ("jwt_secret", "confirm_hmac_secret"):
                value = getattr(self, name).get_secret_value()
                if value.startswith("dev-only") or len(value) < 32:
                    raise ValueError(f"{name.upper()} must be a strong secret in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
