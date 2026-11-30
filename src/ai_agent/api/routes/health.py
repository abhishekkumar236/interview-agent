import logging
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from redis.asyncio import Redis

from ai_agent.api.dependencies import get_database, get_redis
from ai_agent.db.database import Database

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict[str, str]:
    """Liveness: the process is up. Never touches dependencies, so a database outage
    doesn't make the orchestrator restart healthy processes."""
    return {"status": "Ok"}


@router.get("/health/ready")
async def ready(
    database: Annotated[Database, Depends(get_database)],
    redis: Annotated[Redis, Depends(get_redis)],
) -> JSONResponse:
    """Readiness: can this process serve traffic right now? 503 takes it out of the load balancer."""
    checks: dict[str, str] = {}
    try:
        await database.ping()
        checks["database"] = "ok"
    except Exception:  # any failure means "not ready"; the reason goes to the logs
        logger.warning("readiness: database check failed", exc_info=True)
        checks["database"] = "failing"
    try:
        await redis.ping()
        checks["redis"] = "ok"
    except Exception:
        logger.warning("readiness: redis check failed", exc_info=True)
        checks["redis"] = "failing"

    ok = all(value == "ok" for value in checks.values())
    return JSONResponse(
        status_code=200 if ok else 503,
        content={"status": "ready" if ok else "not_ready", "checks": checks},
    )
