from functools import lru_cache
from pathlib import Path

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

    # Same provider and key as the chat model. Vector size is fixed by the
    # migration (EMBEDDING_DIMENSIONS), not configurable.
    embedding_model: str = "gemini-embedding-2"

    storage_dir: Path = Path("data/files")
    document_max_bytes: int = 5 * 1024 * 1024
    document_max_pages: int = 20  # resumes and job descriptions are short
    document_max_chars: int = 100_000  # extracted text
    document_upload_rate_limit_per_minute: int = 10  # per user; uploads cost embeddings

    worker_poll_seconds: float = 1.0  # idle wait between queue checks
    job_lease_seconds: int = 120  # a crashed worker's job is picked up again after this
    job_max_attempts: int = 5
    job_retry_base_seconds: float = 5  # doubles each attempt: 5, 10, 20, 40 (+ jitter)
    job_retry_max_seconds: float = 300

    interview_max_agent_steps: int = 4  # model calls per step, tool rounds included
    # Another request for the same interview waits (409) while a step holds the lease;
    # if the process dies mid-step, the lease runs out and the step can be retried.
    interview_lease_seconds: int = 180
    # Per user, on /continue and /answers (each costs model calls).
    interview_rate_limit_per_minute: int = 10
    # A spoken answer: WAV, 16 kHz mono from the browser (~1.9 MB a minute), so ~5 minutes.
    audio_answer_max_bytes: int = 10 * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]  # values come from env, not arguments
