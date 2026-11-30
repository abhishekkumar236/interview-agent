from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All configuration, read from environment variables (or .env) and validated at startup."""

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    app_name: str
    environment: str
    log_level: str = "INFO"

    llm_base_url: str
    llm_api_key: SecretStr
    llm_model: str
    llm_timeout_seconds: float = 30

    database_url: SecretStr
    database_pool_size: int = 10
    database_timeout_seconds: float = 5  # connect and per-query; a stuck query fails

    redis_url: SecretStr
    redis_timeout_seconds: float = 1

    jwt_secret: SecretStr = Field(min_length=32)
    jwt_issuer: str = "ai-agent"
    access_token_ttl_seconds: int = 15 * 60
    refresh_token_ttl_seconds: int = 30 * 24 * 60 * 60

    auth_rate_limit_per_minute: int = 10  # per client IP, on the /v1/auth endpoints
    user_rate_limit_per_minute: int = 120  # per signed-in user, on every other endpoint


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]  # values come from env, not arguments
