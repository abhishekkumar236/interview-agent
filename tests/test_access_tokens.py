import uuid

import jwt
import pytest

from ai_agent.modules.auth.access_tokens import AccessTokens
from ai_agent.modules.auth.errors import NotAuthenticatedError

SECRET = "s" * 32
USER_ID = uuid.UUID("0190f4c2-0000-7000-8000-000000000001")


def make(
    ttl_seconds: int = 60, secret: str = SECRET, issuer: str = "ai-agent"
) -> AccessTokens:
    return AccessTokens(secret, issuer, ttl_seconds)


def test_issued_token_verifies_to_the_same_user() -> None:
    assert make().verify(make().issue(USER_ID)) == USER_ID


@pytest.mark.parametrize(
    "token",
    [
        make(ttl_seconds=-1).issue(USER_ID),  # expired
        make(secret="o" * 32).issue(USER_ID),  # signed with another secret
        make(issuer="someone-else").issue(USER_ID),  # another issuer
        jwt.encode(
            {"sub": str(USER_ID), "iss": "ai-agent", "exp": 9999999999}, SECRET
        ),  # no iat
        jwt.encode(
            {"sub": "not-a-uuid", "iss": "ai-agent", "iat": 0, "exp": 9999999999},
            SECRET,
        ),
        "not.a.jwt",
    ],
    ids=[
        "expired",
        "other-secret",
        "other-issuer",
        "missing-iat",
        "bad-sub",
        "garbage",
    ],
)
def test_bad_tokens_are_rejected(token: str) -> None:
    with pytest.raises(NotAuthenticatedError):
        make().verify(token)


def test_unsigned_token_is_rejected() -> None:
    """alg "none": a forged token with no signature at all."""
    header = jwt.utils.base64url_encode(b'{"alg":"none","typ":"JWT"}').decode()
    payload = jwt.utils.base64url_encode(
        f'{{"sub":"{USER_ID}","iss":"ai-agent","iat":0,"exp":9999999999}}'.encode()
    ).decode()

    with pytest.raises(NotAuthenticatedError):
        make().verify(f"{header}.{payload}.")
