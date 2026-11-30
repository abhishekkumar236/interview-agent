"""
Shared test setup. Tests run against the real Postgres and Redis from docker-compose,
but on separate stores: the ai_agent_test database and Redis db 1 (TEST_* in .env).
Each test starts with empty tables and an empty Redis, so rate-limit counters don't leak.
"""

import asyncio
import os
from collections.abc import AsyncIterator

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from ai_agent.db.base import Base
from ai_agent.db.database import Database
from ai_agent.main import create_app


class StoreUrls(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    test_database_url: SecretStr
    test_redis_url: SecretStr


def pytest_configure(config: pytest.Config) -> None:
    """Runs before any app code reads settings: points the app at the test stores."""
    urls = StoreUrls()  # type: ignore[call-arg]  # values come from env
    database_url = urls.test_database_url.get_secret_value()
    redis_url = urls.test_redis_url.get_secret_value()
    # Tests drop and truncate tables: refuse to run against anything but test stores.
    if not database_url.endswith("_test") or redis_url.endswith("/0"):
        raise pytest.UsageError(
            "TEST_DATABASE_URL must end in _test; TEST_REDIS_URL not db 0"
        )
    os.environ["DATABASE_URL"] = database_url
    os.environ["REDIS_URL"] = redis_url


@pytest.fixture(scope="session")
async def app() -> AsyncIterator[FastAPI]:
    """Fresh schema from the migrations (so they are tested too), then one app for the run."""
    await _drop_schema(os.environ["DATABASE_URL"])
    await asyncio.to_thread(_migrate, os.environ["DATABASE_URL"])
    application = create_app()
    async with application.router.lifespan_context(application):
        yield application


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    await _clear_data(app)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as http:
        yield http
    app.dependency_overrides.clear()


async def _drop_schema(url: str) -> None:
    engine = create_async_engine(url)
    async with engine.begin() as connection:
        await connection.execute(text("DROP SCHEMA public CASCADE"))
        await connection.execute(text("CREATE SCHEMA public"))
    await engine.dispose()


def _migrate(url: str) -> None:
    config = Config("alembic.ini")
    config.attributes["database_url"] = url
    config.attributes["skip_logging"] = True
    command.upgrade(config, "head")


async def _clear_data(app: FastAPI) -> None:
    database: Database = app.state.database
    tables = ", ".join(table.name for table in Base.metadata.sorted_tables)
    async with database.session() as session:
        await session.execute(text(f"TRUNCATE {tables} CASCADE"))
        await session.commit()
    redis: Redis = app.state.redis
    await redis.flushdb()
