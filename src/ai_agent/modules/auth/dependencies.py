from datetime import timedelta
from functools import lru_cache
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from ai_agent.api.dependencies import RateLimiterDep, SessionDep, SettingsDep
from ai_agent.core.config import get_settings
from ai_agent.modules.auth.access_tokens import AccessTokens
from ai_agent.modules.auth.errors import NotAuthenticatedError
from ai_agent.modules.auth.passwords import PasswordHasher
from ai_agent.modules.auth.repository import RefreshTokenRepository, UserRepository
from ai_agent.modules.auth.service import AuthService

_bearer = HTTPBearer(auto_error=False, description="access_token from /v1/auth/login")


@lru_cache
def get_password_hasher() -> PasswordHasher:
    return PasswordHasher()


@lru_cache
def get_access_tokens() -> AccessTokens:
    settings = get_settings()
    return AccessTokens(
        secret=settings.jwt_secret.get_secret_value(),
        issuer=settings.jwt_issuer,
        ttl_seconds=settings.access_token_ttl_seconds,
    )


def get_auth_service(
    session: SessionDep,
    settings: SettingsDep,
    passwords: Annotated[PasswordHasher, Depends(get_password_hasher)],
    access_tokens: Annotated[AccessTokens, Depends(get_access_tokens)],
) -> AuthService:
    return AuthService(
        session=session,
        users=UserRepository(session),
        refresh_tokens=RefreshTokenRepository(session),
        passwords=passwords,
        access_tokens=access_tokens,
        refresh_token_ttl=timedelta(seconds=settings.refresh_token_ttl_seconds),
    )


async def require_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    access_tokens: Annotated[AccessTokens, Depends(get_access_tokens)],
    rate_limiter: RateLimiterDep,
    settings: SettingsDep,
) -> UUID:
    """
    The signed-in user's id. Every user endpoint depends on this, which gives it
    both checks at once: a valid access token, and the per-user rate limit.
    """
    if credentials is None:
        raise NotAuthenticatedError("no bearer token")
    user_id = access_tokens.verify(credentials.credentials)
    await rate_limiter.hit(f"user:{user_id}", settings.user_rate_limit_per_minute)
    return user_id


async def limit_auth_by_ip(
    request: Request, rate_limiter: RateLimiterDep, settings: SettingsDep
) -> None:
    """Per-IP limit for the sign-in endpoints, which have no user yet. Slows password guessing.
    Behind a proxy, run uvicorn with --proxy-headers so request.client is the real caller."""
    ip = request.client.host if request.client else "unknown"
    await rate_limiter.hit(f"auth-ip:{ip}", settings.auth_rate_limit_per_minute)


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
CurrentUserId = Annotated[UUID, Depends(require_user)]
