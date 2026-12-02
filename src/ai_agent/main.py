from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from redis.asyncio import Redis

from ai_agent.api.errors import register_error_handlers
from ai_agent.api.routes.chat import router as chat_router
from ai_agent.api.routes.health import router as health_router
from ai_agent.core.config import get_settings
from ai_agent.core.logging import RequestContextMiddleware, configure_logging
from ai_agent.db.database import Database
from ai_agent.modules import account, auth, documents, profiles


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    """Opens the connection pools at startup and closes them at shutdown."""
    settings = get_settings()
    database = Database(
        settings.database_url.get_secret_value(),
        pool_size=settings.database_pool_size,
        timeout_seconds=settings.database_timeout_seconds,
    )
    redis = Redis.from_url(
        settings.redis_url.get_secret_value(),
        socket_timeout=settings.redis_timeout_seconds,
        socket_connect_timeout=settings.redis_timeout_seconds,
    )
    app.state.database = database
    app.state.redis = redis
    try:
        yield
    finally:
        await redis.aclose()
        await database.dispose()


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)
    app = FastAPI(title=settings.app_name, lifespan=lifespan)

    app.add_middleware(RequestContextMiddleware)
    app.include_router(health_router)
    app.include_router(auth.router)
    app.include_router(profiles.router)
    app.include_router(documents.router)
    app.include_router(account.router)
    app.include_router(chat_router)
    register_error_handlers(app)
    return app


def main() -> None:
    # factory=True: uvicorn calls create_app() itself, so importing this module has no side effects.
    uvicorn.run(
        "ai_agent.main:create_app",
        factory=True,
        port=3001,
        reload=True,
        log_config=None,  # keep our JSON logging
        access_log=False,  # RequestContextMiddleware logs each request
    )
