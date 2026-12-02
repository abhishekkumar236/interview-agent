"""
Alembic entry point. `uv run alembic upgrade head` migrates the database in DATABASE_URL.
Tests pass another URL in config.attributes["database_url"].
"""

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from ai_agent.core.config import get_settings
from ai_agent.db.base import Base

# Importing the models registers their tables on Base.metadata, for --autogenerate.
from ai_agent.modules.auth import models as _auth_models  # noqa: F401
from ai_agent.modules.documents import models as _document_models  # noqa: F401
from ai_agent.modules.interviews import models as _interview_models  # noqa: F401
from ai_agent.modules.profiles import models as _profile_models  # noqa: F401

config = context.config
if config.config_file_name is not None and not config.attributes.get("skip_logging"):
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def database_url() -> str:
    url = config.attributes.get("database_url")
    if isinstance(url, str):
        return url
    return get_settings().database_url.get_secret_value()


def run_migrations_offline() -> None:
    """`alembic upgrade head --sql`: prints the SQL instead of running it."""
    context.configure(
        url=database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    engine = create_async_engine(database_url())
    async with engine.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_async_migrations())
