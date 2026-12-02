import asyncio
from typing import Any

from conftest import storage_dir
from fastapi import FastAPI
from helpers import bearer, create_account, query_value
from httpx import AsyncClient, Response
from samples import make_docx, make_pdf

from ai_agent.core.config import get_settings
from ai_agent.modules.documents.processor import DocumentProcessor

RESUME_PDF = make_pdf([["Asha Rao", "Sales Lead", "Grew revenue 40% in two years"]])


async def upload(
    client: AsyncClient,
    headers: dict[str, str],
    data: bytes = RESUME_PDF,
    kind: str = "resume",
    filename: str = "cv.pdf",
    title: str | None = None,
) -> Response:
    form = {"kind": kind} | ({"title": title} if title else {})
    return await client.post(
        "/v1/documents", files={"file": (filename, data)}, data=form, headers=headers
    )


async def add_text(
    client: AsyncClient,
    headers: dict[str, str],
    text: str,
    kind: str = "job_description",
) -> Response:
    return await client.post(
        "/v1/documents/text",
        json={"kind": kind, "title": "Sales Lead at Acme", "text": text},
        headers=headers,
    )


async def signed_in(
    client: AsyncClient, email: str = "asha@example.com"
) -> dict[str, str]:
    return bearer(await create_account(client, email))


# --- upload ---


async def test_documents_require_sign_in(client: AsyncClient) -> None:
    responses = [
        await upload(client, {}),
        await client.get("/v1/documents"),
        await client.post("/v1/documents/text", json={}),
    ]

    assert [r.status_code for r in responses] == [401, 401, 401]


async def test_upload_queues_the_document_and_stores_the_file(
    client: AsyncClient,
) -> None:
    headers = await signed_in(client)

    response = await upload(client, headers, filename="C:\\Users\\asha\\My CV.pdf")

    assert response.status_code == 202
    body: dict[str, Any] = response.json()
    assert body["status"] == "pending"
    assert body["kind"] == "resume"
    assert body["content_type"] == "application/pdf"
    assert body["filename"] == "My CV.pdf"  # folder part removed
    assert body["title"] == "My CV.pdf"  # no title given: the file name
    assert body["size_bytes"] == len(RESUME_PDF)
    stored = list(storage_dir().rglob(body["id"]))
    assert len(stored) == 1
    assert stored[0].read_bytes() == RESUME_PDF


async def test_docx_and_pasted_text_are_accepted(client: AsyncClient) -> None:
    headers = await signed_in(client)

    docx = await upload(client, headers, make_docx(["Asha Rao"]), filename="cv.docx")
    text = await add_text(client, headers, "We need a sales lead who can grow revenue.")

    assert docx.status_code == text.status_code == 202
    assert docx.json()["content_type"].endswith("wordprocessingml.document")
    assert text.json()["content_type"] == "text/plain"
    assert text.json()["filename"] is None


async def test_uploading_the_same_file_again_returns_the_existing_document(
    client: AsyncClient,
) -> None:
    headers = await signed_in(client)

    first = await upload(client, headers)
    again = await upload(client, headers, filename="renamed.pdf")
    as_other_kind = await upload(client, headers, kind="job_description")

    assert (first.status_code, again.status_code) == (202, 200)
    assert again.json()["id"] == first.json()["id"]
    assert as_other_kind.status_code == 202
    assert as_other_kind.json()["id"] != first.json()["id"]


async def test_simultaneous_identical_uploads_make_one_document(
    client: AsyncClient, app: FastAPI
) -> None:
    headers = await signed_in(client)

    responses = await asyncio.gather(*(upload(client, headers) for _ in range(5)))

    assert sorted(r.status_code for r in responses) == [200, 200, 200, 200, 202]
    assert len({r.json()["id"] for r in responses}) == 1
    assert await query_value(app, "SELECT count(*) FROM documents") == 1


async def test_upload_rejects_unsupported_empty_and_oversized_files(
    client: AsyncClient,
) -> None:
    headers = await signed_in(client)
    limit = get_settings().document_max_bytes

    png = await upload(
        client, headers, b"\x89PNG\r\n\x1a\n" + b"\x00" * 50, filename="a.pdf"
    )
    empty = await upload(client, headers, b"")
    too_big = await upload(client, headers, b"a" * (limit + 1), filename="a.txt")
    at_limit = await upload(client, headers, b"a" * limit, filename="a.txt")

    assert (png.status_code, png.json()["code"]) == (415, "unsupported_file_type")
    assert (empty.status_code, empty.json()["code"]) == (422, "empty_document")
    assert (too_big.status_code, too_big.json()["code"]) == (413, "document_too_large")
    assert at_limit.status_code == 202


async def test_upload_rejects_unknown_kind(client: AsyncClient) -> None:
    response = await upload(client, await signed_in(client), kind="cover_letter")

    assert response.status_code == 422


async def test_uploads_have_their_own_rate_limit(client: AsyncClient) -> None:
    headers = await signed_in(client)
    limit = get_settings().document_upload_rate_limit_per_minute

    statuses = [
        (await add_text(client, headers, f"job description number {i}")).status_code
        for i in range(limit + 1)
    ]
    listing = await client.get("/v1/documents", headers=headers)

    assert statuses == [202] * limit + [429]
    assert listing.status_code == 200  # other endpoints still work


# --- list and get ---


async def test_list_is_newest_first_filtered_and_paginated(client: AsyncClient) -> None:
    headers = await signed_in(client)
    first = (await add_text(client, headers, "first JD")).json()["id"]
    second = (await add_text(client, headers, "second JD")).json()["id"]
    resume = (await upload(client, headers)).json()["id"]

    everything = (await client.get("/v1/documents", headers=headers)).json()
    page = (
        await client.get(
            "/v1/documents",
            params={"kind": "job_description", "limit": 1},
            headers=headers,
        )
    ).json()
    last_page = (
        await client.get(
            "/v1/documents",
            params={"kind": "job_description", "limit": 1, "offset": 1},
            headers=headers,
        )
    ).json()

    assert [d["id"] for d in everything["items"]] == [resume, second, first]
    assert [d["id"] for d in page["items"]] == [second]
    assert page["has_more"] is True
    assert [d["id"] for d in last_page["items"]] == [first]
    assert last_page["has_more"] is False


async def test_list_rejects_bad_pagination(client: AsyncClient) -> None:
    headers = await signed_in(client)

    for params in [{"limit": 0}, {"limit": 101}, {"offset": -1}]:
        response = await client.get("/v1/documents", params=params, headers=headers)
        assert response.status_code == 422, params


async def test_users_cannot_see_or_touch_each_others_documents(
    client: AsyncClient, app: FastAPI
) -> None:
    asha = await signed_in(client, "asha@example.com")
    ravi = await signed_in(client, "ravi@example.com")
    document_id = (await upload(client, asha)).json()["id"]

    get = await client.get(f"/v1/documents/{document_id}", headers=ravi)
    delete = await client.delete(f"/v1/documents/{document_id}", headers=ravi)
    search = await client.get(
        f"/v1/documents/{document_id}/search", params={"q": "sales"}, headers=ravi
    )
    listing = await client.get("/v1/documents", headers=ravi)

    assert get.status_code == delete.status_code == search.status_code == 404
    assert listing.json()["items"] == []
    assert await query_value(app, "SELECT count(*) FROM documents") == 1


async def test_unknown_document_id_is_404(client: AsyncClient) -> None:
    headers = await signed_in(client)

    response = await client.get(
        "/v1/documents/0190f4c2-0000-7000-8000-000000000001", headers=headers
    )

    assert response.status_code == 404
    assert response.json()["code"] == "document_not_found"


# --- delete ---


async def test_delete_removes_row_chunks_and_file(
    client: AsyncClient, app: FastAPI, processor: DocumentProcessor
) -> None:
    headers = await signed_in(client)
    document_id = (await upload(client, headers)).json()["id"]
    await processor.process_next()

    first = await client.delete(f"/v1/documents/{document_id}", headers=headers)
    second = await client.delete(f"/v1/documents/{document_id}", headers=headers)

    assert (first.status_code, second.status_code) == (204, 404)
    assert await query_value(app, "SELECT count(*) FROM documents") == 0
    assert await query_value(app, "SELECT count(*) FROM document_chunks") == 0
    assert list(storage_dir().rglob(document_id)) == []


# --- search ---


async def test_search_before_processing_is_409(client: AsyncClient) -> None:
    headers = await signed_in(client)
    document_id = (await upload(client, headers)).json()["id"]

    response = await client.get(
        f"/v1/documents/{document_id}/search", params={"q": "sales"}, headers=headers
    )

    assert response.status_code == 409
    assert response.json()["code"] == "document_not_ready"


async def test_search_returns_the_closest_chunks_first(
    client: AsyncClient, processor: DocumentProcessor
) -> None:
    headers = await signed_in(client)
    sections = [
        "Experience. "
        + "Managed enterprise sales accounts and negotiated contracts. " * 12,
        "Education. " + "Studied commerce and economics at university. " * 12,
        "Hobbies. " + "Plays football and chess on weekends. " * 12,
    ]
    document = (
        await add_text(client, headers, "\n\n".join(sections), kind="resume")
    ).json()
    await processor.process_next()

    detail = (
        await client.get(f"/v1/documents/{document['id']}", headers=headers)
    ).json()
    search = await client.get(
        f"/v1/documents/{document['id']}/search",
        params={"q": "football and chess", "limit": 2},
        headers=headers,
    )

    assert detail["status"] == "ready"
    assert detail["chunk_count"] == 3
    results = search.json()["results"]
    assert len(results) == 2
    assert results[0]["text"].startswith("Hobbies.")
    assert results[0]["score"] > results[1]["score"]
