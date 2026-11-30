from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt

from ai_agent.modules.auth.errors import NotAuthenticatedError


class AccessTokens:
    """
    Short-lived signed tokens (JWT, HS256) that say which user is calling.
    Checked with the secret alone, no database query, which is why they must expire quickly.

    issue(user_id) -> "eyJhbGciOi..."   claims: {"sub": "<user id>", "iss": "ai-agent", "iat": ..., "exp": ...}
    """

    _ALGORITHM = "HS256"

    def __init__(self, secret: str, issuer: str, ttl_seconds: int) -> None:
        self._secret = secret
        self._issuer = issuer
        self.ttl_seconds = ttl_seconds

    def issue(self, user_id: UUID) -> str:
        now = datetime.now(UTC)
        claims = {
            "sub": str(user_id),
            "iss": self._issuer,
            "iat": now,
            "exp": now + timedelta(seconds=self.ttl_seconds),
        }
        return jwt.encode(claims, self._secret, algorithm=self._ALGORITHM)

    def verify(self, token: str) -> UUID:
        """Returns the user id, or raises NotAuthenticatedError for any bad token."""
        try:
            claims = jwt.decode(
                token,
                self._secret,
                # A fixed list: never trust the algorithm the token itself names ("none").
                algorithms=[self._ALGORITHM],
                issuer=self._issuer,
                options={"require": ["sub", "iss", "iat", "exp"]},
            )
            return UUID(claims["sub"])
        except (jwt.InvalidTokenError, ValueError) as exc:
            raise NotAuthenticatedError(
                f"bad access token: {type(exc).__name__}"
            ) from exc
