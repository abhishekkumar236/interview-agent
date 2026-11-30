import json
import logging

import pytest
from httpx import AsyncClient
from redis.asyncio import Redis

from ai_agent.core.logging import JsonFormatter, request_id_var
from ai_agent.core.rate_limit import RateLimiter, RateLimiterUnavailableError


async def test_health_check(client: AsyncClient) -> None:
    response = await client.get("/health")

    assert response.json() == {"status": "Ok"}


async def test_ready_when_database_and_redis_answer(client: AsyncClient) -> None:
    response = await client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "checks": {"database": "ok", "redis": "ok"},
    }


async def test_every_response_carries_a_request_id(client: AsyncClient) -> None:
    generated = await client.get("/health")
    kept = await client.get("/health", headers={"X-Request-ID": "trace-1234abcd"})
    unsafe = await client.get(
        "/health", headers={"X-Request-ID": "bad id\nwith newline"}
    )

    assert len(generated.headers["x-request-id"]) == 32
    assert kept.headers["x-request-id"] == "trace-1234abcd"
    assert unsafe.headers["x-request-id"] != "bad id\nwith newline"


async def test_unknown_route_returns_problem_details(client: AsyncClient) -> None:
    response = await client.get("/v1/does-not-exist")

    assert response.status_code == 404
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json()["code"] == "not_found"


async def test_rate_limiter_fails_closed_when_redis_is_unreachable() -> None:
    unreachable = Redis(host="127.0.0.1", port=1, socket_connect_timeout=0.2)
    limiter = RateLimiter(unreachable)

    with pytest.raises(RateLimiterUnavailableError):
        await limiter.hit("user:1", limit=10)
    await unreachable.aclose()


def test_json_log_line_has_request_id_and_extra_fields() -> None:
    record = logging.makeLogRecord(
        {"name": "test", "levelname": "INFO", "msg": "request", "status": 200}
    )
    token = request_id_var.set("abc12345")
    try:
        line = json.loads(JsonFormatter().format(record))
    finally:
        request_id_var.reset(token)

    assert line["message"] == "request"
    assert line["request_id"] == "abc12345"
    assert line["status"] == 200
