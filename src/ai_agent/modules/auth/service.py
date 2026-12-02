import hashlib
import logging
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from ai_agent.modules.auth.access_tokens import AccessTokens
from ai_agent.modules.auth.errors import (
    EmailTakenError,
    InvalidCredentialsError,
    InvalidRefreshTokenError,
    NotAuthenticatedError,
    PasswordIncorrectError,
)
from ai_agent.modules.auth.models import User
from ai_agent.modules.auth.passwords import PasswordHasher
from ai_agent.modules.auth.repository import RefreshTokenRepository, UserRepository
from ai_agent.modules.auth.schemas import TokenPair

logger = logging.getLogger(__name__)


class AuthService:
    """
    Sign-up, sign-in and sessions.

    A session is a "family" of refresh tokens. Each refresh uses up the old token and
    issues a new one (rotation). If a used token comes back, someone may have stolen
    it, so the whole family is revoked and both the thief and the user must sign in again.
    """

    def __init__(
        self,
        session: AsyncSession,
        users: UserRepository,
        refresh_tokens: RefreshTokenRepository,
        passwords: PasswordHasher,
        access_tokens: AccessTokens,
        refresh_token_ttl: timedelta,
    ) -> None:
        self._session = session
        self._users = users
        self._refresh_tokens = refresh_tokens
        self._passwords = passwords
        self._access_tokens = access_tokens
        self._refresh_token_ttl = refresh_token_ttl

    async def register(self, email: str, password: str) -> User:
        password_hash = await self._passwords.hash(password)
        user = await self._users.create(email, password_hash)
        if user is None:
            raise EmailTakenError("email already registered")
        await self._session.commit()
        return user

    async def login(self, email: str, password: str) -> TokenPair:
        user = await self._users.get_by_email(email)
        valid = await self._passwords.verify(
            user.password_hash if user else None, password
        )
        if user is None or not valid:
            raise InvalidCredentialsError("login failed")

        tokens = self._issue_tokens(user.id, family_id=uuid.uuid4())
        await self._session.commit()
        return tokens

    async def refresh(self, refresh_token: str) -> TokenPair:
        token_hash = self._hash(refresh_token)
        now = datetime.now(UTC)

        used = await self._refresh_tokens.use(token_hash, now)
        if used is None:
            await self._revoke_family_if_reused(token_hash, now)
            raise InvalidRefreshTokenError("refresh token unknown, used or expired")

        tokens = self._issue_tokens(used.user_id, used.family_id)
        await self._session.commit()
        return tokens

    async def logout(self, refresh_token: str) -> None:
        """Ends the session the token belongs to. Unknown tokens are ignored, so it's safe to repeat."""
        token = await self._refresh_tokens.get_by_hash(self._hash(refresh_token))
        if token is not None:
            await self._refresh_tokens.revoke_family(token.family_id, datetime.now(UTC))
            await self._session.commit()

    async def get_user(self, user_id: UUID) -> User:
        user = await self._users.get(user_id)
        if user is None:  # valid token, but the account is gone
            raise NotAuthenticatedError("user from access token not found")
        return user

    async def check_password(self, user_id: UUID, password: str) -> None:
        """For risky actions (deleting the account): a stolen access token alone isn't enough."""
        user = await self.get_user(user_id)
        if not await self._passwords.verify(user.password_hash, password):
            raise PasswordIncorrectError("password check failed")

    async def delete_user(self, user_id: UUID) -> None:
        await self._users.delete(user_id)
        await self._session.commit()

    async def _revoke_family_if_reused(self, token_hash: bytes, now: datetime) -> None:
        token = await self._refresh_tokens.get_by_hash(token_hash)
        if token is None or token.revoked_at is None:
            return  # unknown, or only expired: nothing suspicious
        await self._refresh_tokens.revoke_family(token.family_id, now)
        await self._session.commit()
        logger.warning(
            "refresh token reused; session revoked",
            extra={"user_id": str(token.user_id), "family_id": str(token.family_id)},
        )

    def _issue_tokens(self, user_id: UUID, family_id: UUID) -> TokenPair:
        refresh_token = secrets.token_urlsafe(32)  # 256 random bits
        self._refresh_tokens.add(
            user_id=user_id,
            family_id=family_id,
            token_hash=self._hash(refresh_token),
            expires_at=datetime.now(UTC) + self._refresh_token_ttl,
        )
        return TokenPair(
            access_token=self._access_tokens.issue(user_id),
            refresh_token=refresh_token,
            expires_in=self._access_tokens.ttl_seconds,
        )

    def _hash(self, refresh_token: str) -> bytes:
        # A fast hash is enough here: the token is 256 random bits, not a guessable password.
        return hashlib.sha256(refresh_token.encode()).digest()
