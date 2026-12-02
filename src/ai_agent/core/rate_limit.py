import time
from collections.abc import Callable

from redis.asyncio import Redis
from redis.exceptions import RedisError

from ai_agent.core.errors import AppError


class RateLimitedError(AppError):
    status = 429
    code = "rate_limited"
    title = "Too many requests. Try again later."

    def __init__(self, retry_after_seconds: int) -> None:
        super().__init__(f"retry after {retry_after_seconds}s")
        self.retry_after_seconds = retry_after_seconds

    def headers(self) -> dict[str, str]:
        return {"Retry-After": str(self.retry_after_seconds)}


class RateLimiterUnavailableError(AppError):
    status = 503
    code = "rate_limiter_unavailable"
    title = "The service is temporarily unavailable."


class RateLimiter:
    """
    Fixed-window counter in Redis: at most `limit` hits per key per window.
    hit("user:42", limit=120) -> counts into key "rate:user:42:<minute number>"

    Fails closed: if Redis is down, requests get 503 instead of passing unlimited.
    Trade-off of a fixed window: up to 2x `limit` can pass around a window boundary.
    """

    def __init__(self, redis: Redis, clock: Callable[[], float] = time.time) -> None:
        self._redis = redis
        # Tests pass a fixed clock, so a test never straddles two windows.
        self._clock = clock

    async def hit(self, key: str, limit: int, window_seconds: int = 60) -> None:
        now = self._clock()
        redis_key = f"rate:{key}:{int(now // window_seconds)}"
        try:
            # One round trip; both commands run together (MULTI/EXEC).
            async with self._redis.pipeline(transaction=True) as pipe:
                pipe.incr(redis_key)
                pipe.expire(redis_key, window_seconds)
                count, _ = await pipe.execute()
        except RedisError as exc:
            raise RateLimiterUnavailableError("redis call failed") from exc

        if count > limit:
            raise RateLimitedError(window_seconds - int(now % window_seconds))
