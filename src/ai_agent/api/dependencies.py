from collections.abc import AsyncIterator
from functools import lru_cache
from typing import Annotated

from fastapi import Depends, Request
from openai import AsyncOpenAI
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from ai_agent.core.config import Settings, get_settings
from ai_agent.core.rate_limit import RateLimiter
from ai_agent.db.database import Database
from ai_agent.llm.openai_compatible import (
    OpenAICompatibleProvider,
    OpenAICompatibleTranscriber,
)
from ai_agent.llm.provider import LLMProvider
from ai_agent.llm.transcription import Transcriber

# Shared building blocks for the API and the worker.
# Database and Redis are created once in main.lifespan and kept on app.state;
# the @lru_cache ones are built once per process on first use.


@lru_cache
def get_openai_client() -> AsyncOpenAI:
    """One HTTP connection pool to the model provider, shared by chat and embeddings."""
    settings = get_settings()
    return AsyncOpenAI(
        api_key=settings.llm_api_key.get_secret_value(),
        base_url=settings.llm_base_url,
        timeout=settings.llm_timeout_seconds,
        max_retries=0,  # we build our own retries in M6
    )


@lru_cache
def get_llm_provider() -> LLMProvider:
    return OpenAICompatibleProvider(get_openai_client(), get_settings().llm_model)


@lru_cache
def get_transcriber() -> Transcriber:
    # The chat model reads audio too; a dedicated speech model can replace it here.
    return OpenAICompatibleTranscriber(get_openai_client(), get_settings().llm_model)


def get_database(request: Request) -> Database:
    database: Database = request.app.state.database
    return database


def get_redis(request: Request) -> Redis:
    redis: Redis = request.app.state.redis
    return redis


async def get_session(
    database: Annotated[Database, Depends(get_database)],
) -> AsyncIterator[AsyncSession]:
    """One session per request. Services commit; anything not committed is rolled back here."""
    async with database.session() as session:
        yield session


def get_rate_limiter(redis: Annotated[Redis, Depends(get_redis)]) -> RateLimiter:
    return RateLimiter(redis)


SettingsDep = Annotated[Settings, Depends(get_settings)]
SessionDep = Annotated[AsyncSession, Depends(get_session)]
RateLimiterDep = Annotated[RateLimiter, Depends(get_rate_limiter)]
