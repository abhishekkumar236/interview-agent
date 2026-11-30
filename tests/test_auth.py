import asyncio
from uuid import UUID

from fastapi import FastAPI
from helpers import PASSWORD, bearer, create_account, query_value, run_sql
from httpx import AsyncClient

from ai_agent.core.config import get_settings
from ai_agent.modules.auth.access_tokens import AccessTokens

# --- register ---


async def test_register_creates_account_and_stores_only_a_hash(
    client: AsyncClient, app: FastAPI
) -> None:
    response = await client.post(
        "/v1/auth/register", json={"email": "asha@example.com", "password": PASSWORD}
    )

    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"id", "email", "created_at"}
    assert body["email"] == "asha@example.com"
    stored = await query_value(app, "SELECT password_hash FROM users")
    assert stored.startswith("$argon2id$")
    assert PASSWORD not in stored


async def test_register_treats_email_case_insensitively(client: AsyncClient) -> None:
    first = await client.post(
        "/v1/auth/register", json={"email": "Asha@Example.com", "password": PASSWORD}
    )
    second = await client.post(
        "/v1/auth/register", json={"email": "asha@example.com", "password": PASSWORD}
    )

    assert first.json()["email"] == "asha@example.com"
    assert second.status_code == 409
    assert second.json()["code"] == "email_taken"


async def test_register_rejects_short_password_without_echoing_it(
    client: AsyncClient,
) -> None:
    response = await client.post(
        "/v1/auth/register",
        json={"email": "asha@example.com", "password": "eleven-char"},
    )

    assert response.status_code == 422
    assert response.headers["content-type"] == "application/problem+json"
    body = response.json()
    assert body["code"] == "validation_failed"
    assert body["errors"][0]["loc"] == ["body", "password"]
    assert "eleven-char" not in response.text


async def test_register_accepts_password_of_exactly_12_characters(
    client: AsyncClient,
) -> None:
    response = await client.post(
        "/v1/auth/register",
        json={"email": "asha@example.com", "password": "twelve-chars"},
    )

    assert response.status_code == 201


async def test_register_rejects_invalid_email(client: AsyncClient) -> None:
    response = await client.post(
        "/v1/auth/register", json={"email": "not-an-email", "password": PASSWORD}
    )

    assert response.status_code == 422


async def test_simultaneous_registrations_with_one_email_create_one_account(
    client: AsyncClient, app: FastAPI
) -> None:
    body = {"email": "asha@example.com", "password": PASSWORD}

    responses = await asyncio.gather(
        *(client.post("/v1/auth/register", json=body) for _ in range(10))
    )

    assert sorted(r.status_code for r in responses) == [201] + [409] * 9
    assert await query_value(app, "SELECT count(*) FROM users") == 1


# --- login and access tokens ---


async def test_login_returns_tokens_that_identify_the_user(client: AsyncClient) -> None:
    tokens = await create_account(client)

    me = await client.get("/v1/me", headers=bearer(tokens))

    assert tokens["token_type"] == "bearer"
    assert tokens["expires_in"] == 900
    assert me.status_code == 200
    assert me.json()["email"] == "asha@example.com"


async def test_login_gives_same_answer_for_wrong_password_and_unknown_email(
    client: AsyncClient,
) -> None:
    await create_account(client)

    wrong_password = await client.post(
        "/v1/auth/login",
        json={"email": "asha@example.com", "password": "wrong password!"},
    )
    unknown_email = await client.post(
        "/v1/auth/login", json={"email": "nobody@example.com", "password": PASSWORD}
    )

    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()
    assert wrong_password.json()["code"] == "invalid_credentials"


async def test_me_without_token_returns_401_with_bearer_challenge(
    client: AsyncClient,
) -> None:
    response = await client.get("/v1/me")

    assert response.status_code == 401
    assert response.json()["code"] == "not_authenticated"
    assert response.headers["www-authenticate"] == "Bearer"


async def test_me_rejects_bad_access_tokens(client: AsyncClient) -> None:
    tokens = await create_account(client)
    settings = get_settings()
    user_id = (await client.get("/v1/me", headers=bearer(tokens))).json()["id"]

    expired = AccessTokens(
        settings.jwt_secret.get_secret_value(), settings.jwt_issuer, ttl_seconds=-1
    ).issue(UUID(user_id))
    other_secret = AccessTokens("x" * 32, settings.jwt_issuer, 60).issue(UUID(user_id))

    for token in ["garbage", expired, other_secret, tokens["refresh_token"]]:
        response = await client.get(
            "/v1/me", headers={"Authorization": f"Bearer {token}"}
        )
        assert response.status_code == 401, token


# --- refresh rotation ---


async def test_refresh_returns_new_pair_and_old_refresh_token_stops_working(
    client: AsyncClient,
) -> None:
    tokens = await create_account(client)

    refreshed = await client.post(
        "/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    reused = await client.post(
        "/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )

    assert refreshed.status_code == 200
    new = refreshed.json()
    assert new["refresh_token"] != tokens["refresh_token"]
    assert (await client.get("/v1/me", headers=bearer(new))).status_code == 200
    assert reused.status_code == 401
    assert reused.json()["code"] == "invalid_refresh_token"


async def test_reusing_an_old_refresh_token_ends_that_session(
    client: AsyncClient,
) -> None:
    first = await create_account(client)
    second = (
        await client.post(
            "/v1/auth/refresh", json={"refresh_token": first["refresh_token"]}
        )
    ).json()

    # Someone replays the already-used token (stolen?) ...
    await client.post(
        "/v1/auth/refresh", json={"refresh_token": first["refresh_token"]}
    )
    # ... so the newest token of that session no longer works either.
    response = await client.post(
        "/v1/auth/refresh", json={"refresh_token": second["refresh_token"]}
    )

    assert response.status_code == 401


async def test_reuse_in_one_session_leaves_other_sessions_signed_in(
    client: AsyncClient,
) -> None:
    phone = await create_account(client)
    laptop = (
        await client.post(
            "/v1/auth/login", json={"email": "asha@example.com", "password": PASSWORD}
        )
    ).json()
    await client.post(
        "/v1/auth/refresh", json={"refresh_token": phone["refresh_token"]}
    )
    await client.post(
        "/v1/auth/refresh", json={"refresh_token": phone["refresh_token"]}
    )

    response = await client.post(
        "/v1/auth/refresh", json={"refresh_token": laptop["refresh_token"]}
    )

    assert response.status_code == 200


async def test_expired_refresh_token_is_rejected(
    client: AsyncClient, app: FastAPI
) -> None:
    tokens = await create_account(client)
    await run_sql(
        app, "UPDATE refresh_tokens SET expires_at = now() - interval '1 second'"
    )

    response = await client.post(
        "/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )

    assert response.status_code == 401


async def test_simultaneous_refreshes_with_one_token_succeed_only_once(
    client: AsyncClient,
) -> None:
    tokens = await create_account(client)
    body = {"refresh_token": tokens["refresh_token"]}

    responses = await asyncio.gather(
        *(client.post("/v1/auth/refresh", json=body) for _ in range(5))
    )

    assert sorted(r.status_code for r in responses) == [200] + [401] * 4


# --- logout ---


async def test_logout_ends_session_and_is_safe_to_repeat(client: AsyncClient) -> None:
    tokens = await create_account(client)
    body = {"refresh_token": tokens["refresh_token"]}

    first = await client.post("/v1/auth/logout", json=body)
    second = await client.post("/v1/auth/logout", json=body)
    refresh = await client.post("/v1/auth/refresh", json=body)
    unknown = await client.post(
        "/v1/auth/logout", json={"refresh_token": "never-issued"}
    )

    assert first.status_code == second.status_code == unknown.status_code == 204
    assert refresh.status_code == 401


# --- rate limits ---


async def test_auth_endpoints_are_rate_limited_per_ip(client: AsyncClient) -> None:
    limit = get_settings().auth_rate_limit_per_minute
    body = {"email": "asha@example.com", "password": "wrong password!"}

    statuses = [
        (await client.post("/v1/auth/login", json=body)).status_code
        for _ in range(limit)
    ]
    blocked = await client.post("/v1/auth/login", json=body)

    assert statuses == [401] * limit
    assert blocked.status_code == 429
    assert blocked.json()["code"] == "rate_limited"
    assert 1 <= int(blocked.headers["retry-after"]) <= 60


async def test_signed_in_endpoints_are_rate_limited_per_user(
    client: AsyncClient,
) -> None:
    limit = get_settings().user_rate_limit_per_minute
    asha = bearer(await create_account(client, "asha@example.com"))
    ravi = bearer(await create_account(client, "ravi@example.com"))

    for _ in range(limit):
        assert (await client.get("/v1/me", headers=asha)).status_code == 200
    blocked = await client.get("/v1/me", headers=asha)
    other_user = await client.get("/v1/me", headers=ravi)

    assert blocked.status_code == 429
    assert other_user.status_code == 200
