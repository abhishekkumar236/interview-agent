from conftest import storage_dir
from fastapi import FastAPI
from helpers import PASSWORD, bearer, create_account, query_value
from httpx import AsyncClient

from ai_agent.modules.documents.processor import DocumentProcessor


async def set_up_user(client: AsyncClient, email: str) -> dict[str, str]:
    """A user with a profile and one processed document."""
    tokens = await create_account(client, email)
    headers = bearer(tokens)
    await client.put(
        "/v1/profile",
        json={"full_name": "Someone", "target_role": "Designer"},
        headers=headers,
    )
    await client.post(
        "/v1/documents/text",
        json={"kind": "resume", "title": "CV", "text": f"Resume of {email}"},
        headers=headers,
    )
    return {**headers, "refresh_token": tokens["refresh_token"]}


async def count(app: FastAPI, table: str) -> int:
    value: int = await query_value(app, f"SELECT count(*) FROM {table}")
    return value


async def test_delete_account_needs_sign_in(client: AsyncClient) -> None:
    response = await client.request("DELETE", "/v1/me", json={"password": PASSWORD})

    assert response.status_code == 401


async def test_wrong_password_deletes_nothing(
    client: AsyncClient, app: FastAPI
) -> None:
    asha = await set_up_user(client, "asha@example.com")

    response = await client.request(
        "DELETE",
        "/v1/me",
        json={"password": "not my password"},
        headers={"Authorization": asha["Authorization"]},
    )

    assert response.status_code == 403
    assert response.json()["code"] == "password_incorrect"
    assert await count(app, "users") == 1
    assert await count(app, "documents") == 1


async def test_delete_account_erases_everything_of_that_user_only(
    client: AsyncClient, app: FastAPI, processor: DocumentProcessor
) -> None:
    asha = await set_up_user(client, "asha@example.com")
    ravi = await set_up_user(client, "ravi@example.com")
    while await processor.process_next():
        pass
    asha_auth = {"Authorization": asha["Authorization"]}
    asha_id = (await client.get("/v1/me", headers=asha_auth)).json()["id"]

    response = await client.request(
        "DELETE", "/v1/me", json={"password": PASSWORD}, headers=asha_auth
    )

    assert response.status_code == 204
    for table in ["users", "profiles", "documents", "document_chunks"]:
        assert await count(app, table) == 1, table  # only Ravi's row is left
    assert not (storage_dir() / "documents" / asha_id).exists()
    assert len(list((storage_dir() / "documents").iterdir())) == 1  # Ravi's folder
    # Asha is signed out everywhere: no account, no sessions.
    assert (await client.get("/v1/me", headers=asha_auth)).status_code == 401
    refresh = await client.post(
        "/v1/auth/refresh", json={"refresh_token": asha["refresh_token"]}
    )
    assert refresh.status_code == 401
    login = await client.post(
        "/v1/auth/login", json={"email": "asha@example.com", "password": PASSWORD}
    )
    assert login.status_code == 401
    # Ravi is untouched.
    ravi_auth = {"Authorization": ravi["Authorization"]}
    assert (await client.get("/v1/documents", headers=ravi_auth)).json()["items"]
