import asyncio

from fastapi import FastAPI
from helpers import bearer, create_account, query_value, run_sql
from httpx import AsyncClient

PROFILE = {
    "full_name": "Asha Rao",
    "target_role": "Product Marketing Manager",
    "industry": "B2B SaaS",
    "years_experience": 4,
}


async def test_profile_requires_sign_in(client: AsyncClient) -> None:
    get = await client.get("/v1/profile")
    put = await client.put("/v1/profile", json=PROFILE)

    assert get.status_code == put.status_code == 401


async def test_get_profile_before_creating_one_returns_404(client: AsyncClient) -> None:
    headers = bearer(await create_account(client))

    response = await client.get("/v1/profile", headers=headers)

    assert response.status_code == 404
    assert response.json()["code"] == "profile_not_found"


async def test_put_creates_profile_and_get_returns_it(client: AsyncClient) -> None:
    headers = bearer(await create_account(client))

    saved = await client.put("/v1/profile", json=PROFILE, headers=headers)
    fetched = await client.get("/v1/profile", headers=headers)

    assert saved.status_code == 200
    assert fetched.json() == saved.json()
    assert {k: fetched.json()[k] for k in PROFILE} == PROFILE


async def test_put_replaces_whole_profile_and_is_safe_to_repeat(
    client: AsyncClient, app: FastAPI
) -> None:
    headers = bearer(await create_account(client))
    await client.put("/v1/profile", json=PROFILE, headers=headers)
    replacement = {"full_name": "Asha Rao", "target_role": "Sales Lead"}

    first = await client.put("/v1/profile", json=replacement, headers=headers)
    second = await client.put("/v1/profile", json=replacement, headers=headers)

    body = second.json()
    assert first.status_code == second.status_code == 200
    assert body["target_role"] == "Sales Lead"
    assert body["industry"] is None  # left out = cleared, because PUT replaces
    assert await query_value(app, "SELECT count(*) FROM profiles") == 1


async def test_put_strips_surrounding_spaces(client: AsyncClient) -> None:
    headers = bearer(await create_account(client))

    response = await client.put(
        "/v1/profile",
        json={"full_name": "  Asha Rao ", "target_role": " Designer "},
        headers=headers,
    )

    assert response.json()["full_name"] == "Asha Rao"
    assert response.json()["target_role"] == "Designer"


async def test_put_rejects_values_outside_limits(client: AsyncClient) -> None:
    headers = bearer(await create_account(client))
    invalid = [
        {**PROFILE, "years_experience": -1},
        {**PROFILE, "years_experience": 61},
        {**PROFILE, "full_name": "a" * 101},
        {**PROFILE, "target_role": "   "},
        {"full_name": "Asha Rao"},
    ]

    for body in invalid:
        response = await client.put("/v1/profile", json=body, headers=headers)
        assert response.status_code == 422, body


async def test_put_accepts_values_on_the_limits(client: AsyncClient) -> None:
    headers = bearer(await create_account(client))
    body = {**PROFILE, "full_name": "a" * 100, "years_experience": 60}

    response = await client.put("/v1/profile", json=body, headers=headers)

    assert response.status_code == 200


async def test_users_only_see_and_change_their_own_profile(client: AsyncClient) -> None:
    asha = bearer(await create_account(client, "asha@example.com"))
    ravi = bearer(await create_account(client, "ravi@example.com"))
    await client.put("/v1/profile", json=PROFILE, headers=asha)

    ravi_before = await client.get("/v1/profile", headers=ravi)
    await client.put(
        "/v1/profile",
        json={"full_name": "Ravi", "target_role": "Designer"},
        headers=ravi,
    )
    asha_after = await client.get("/v1/profile", headers=asha)

    assert ravi_before.status_code == 404
    assert asha_after.json()["full_name"] == "Asha Rao"


async def test_simultaneous_saves_leave_exactly_one_profile(
    client: AsyncClient, app: FastAPI
) -> None:
    headers = bearer(await create_account(client))

    responses = await asyncio.gather(
        *(client.put("/v1/profile", json=PROFILE, headers=headers) for _ in range(10))
    )

    assert {r.status_code for r in responses} == {200}
    assert await query_value(app, "SELECT count(*) FROM profiles") == 1


async def test_deleting_the_user_deletes_their_profile(
    client: AsyncClient, app: FastAPI
) -> None:
    headers = bearer(await create_account(client))
    await client.put("/v1/profile", json=PROFILE, headers=headers)

    await run_sql(app, "DELETE FROM users")

    assert await query_value(app, "SELECT count(*) FROM profiles") == 0
    assert await query_value(app, "SELECT count(*) FROM refresh_tokens") == 0
