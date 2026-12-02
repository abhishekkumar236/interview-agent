import asyncio
from datetime import timedelta
from typing import Any

from conftest import storage_dir
from fakes import FakeEmbedder
from fastapi import FastAPI
from helpers import bearer, create_account, query_row, query_value, run_sql
from httpx import AsyncClient
from samples import make_pdf

from ai_agent.core.config import get_settings
from ai_agent.db.database import Database
from ai_agent.llm.provider import LLMTimeoutError
from ai_agent.modules.documents.processor import DocumentProcessor
from ai_agent.modules.documents.repository import DocumentRepository
from ai_agent.worker import Worker

LEASE = timedelta(seconds=120)


async def queue_document(
    client: AsyncClient, text: str = "Sales lead, 8 years."
) -> str:
    headers = bearer(await create_account(client))
    response = await client.post(
        "/v1/documents/text",
        json={"kind": "resume", "title": "CV", "text": text},
        headers=headers,
    )
    assert response.status_code == 202
    document_id: str = response.json()["id"]
    return document_id


async def status_of(app: FastAPI, document_id: str) -> tuple[Any, ...]:
    """(status, failure_code, attempts)"""
    return await query_row(
        app,
        f"SELECT status, failure_code, attempts FROM documents WHERE id = '{document_id}'",
    )


async def test_empty_queue_does_nothing(
    app: FastAPI, client: AsyncClient, processor: DocumentProcessor
) -> None:
    assert await processor.process_next() is False


async def test_processing_extracts_text_and_stores_one_vector_per_chunk(
    app: FastAPI,
    client: AsyncClient,
    processor: DocumentProcessor,
    embedder: FakeEmbedder,
) -> None:
    document_id = await queue_document(client, "Asha Rao\n\nSales lead, 8 years.")

    assert await processor.process_next() is True

    assert await status_of(app, document_id) == ("ready", None, 1)
    assert (
        await query_value(app, f"SELECT text FROM documents WHERE id = '{document_id}'")
        == "Asha Rao\n\nSales lead, 8 years."
    )
    assert (
        await query_value(
            app,
            f"SELECT count(*) FROM document_chunks WHERE document_id = '{document_id}'",
        )
        == 1
    )
    assert await query_value(
        app,
        f"SELECT processed_at IS NOT NULL FROM documents WHERE id = '{document_id}'",
    )
    assert embedder.calls == [["Asha Rao\n\nSales lead, 8 years."]]


async def test_unreadable_file_fails_at_once_without_retry(
    app: FastAPI, client: AsyncClient, processor: DocumentProcessor
) -> None:
    headers = bearer(await create_account(client))
    blank_pdf = make_pdf([[]])  # like a scanned PDF: no text layer
    response = await client.post(
        "/v1/documents",
        files={"file": ("scan.pdf", blank_pdf)},
        data={"kind": "resume"},
        headers=headers,
    )
    document_id = response.json()["id"]

    await processor.process_next()
    detail = (await client.get(f"/v1/documents/{document_id}", headers=headers)).json()

    assert (detail["status"], detail["failure_code"]) == ("failed", "no_text_found")
    assert await processor.process_next() is False  # not queued again


async def test_embedding_failure_is_retried_later_with_backoff(
    app: FastAPI,
    client: AsyncClient,
    processor: DocumentProcessor,
    embedder: FakeEmbedder,
) -> None:
    document_id = await queue_document(client)
    embedder.errors = [LLMTimeoutError("slow")]

    await processor.process_next()

    assert await status_of(app, document_id) == ("pending", None, 1)
    wait = await query_value(
        app,
        f"SELECT extract(epoch FROM next_attempt_at - now()) FROM documents WHERE id = '{document_id}'",
    )
    base = get_settings().job_retry_base_seconds
    assert base * 0.5 - 1 <= float(wait) <= base  # first retry: 2.5..5 s, with jitter
    assert await processor.process_next() is False  # not due yet

    await run_sql(
        app, f"UPDATE documents SET next_attempt_at = now() WHERE id = '{document_id}'"
    )
    await processor.process_next()

    assert await status_of(app, document_id) == ("ready", None, 2)


async def test_document_fails_after_the_last_attempt(
    app: FastAPI,
    client: AsyncClient,
    processor: DocumentProcessor,
    embedder: FakeEmbedder,
) -> None:
    document_id = await queue_document(client)
    max_attempts = get_settings().job_max_attempts
    await run_sql(
        app,
        f"UPDATE documents SET attempts = {max_attempts - 1} WHERE id = '{document_id}'",
    )
    embedder.errors = [LLMTimeoutError("slow")]

    await processor.process_next()

    assert await status_of(app, document_id) == (
        "failed",
        "processing_failed",
        max_attempts,
    )


async def test_missing_file_fails_the_document(
    app: FastAPI, client: AsyncClient, processor: DocumentProcessor
) -> None:
    document_id = await queue_document(client)
    for path in storage_dir().rglob(document_id):
        path.unlink()

    await processor.process_next()

    assert await status_of(app, document_id) == ("failed", "file_missing", 1)


async def test_job_of_a_crashed_worker_is_picked_up_after_its_lease(
    app: FastAPI, client: AsyncClient, processor: DocumentProcessor
) -> None:
    document_id = await queue_document(client)
    database: Database = app.state.database
    async with database.session() as session:  # a worker claims the job, then dies
        await DocumentRepository(session).claim_next(LEASE)
        await session.commit()

    assert await processor.process_next() is False  # lease still running

    await run_sql(
        app, f"UPDATE documents SET next_attempt_at = now() WHERE id = '{document_id}'"
    )
    assert await processor.process_next() is True

    assert await status_of(app, document_id) == ("ready", None, 2)


async def test_a_worker_whose_lease_ran_out_cannot_overwrite_the_newer_result(
    app: FastAPI, client: AsyncClient
) -> None:
    await queue_document(client)
    database: Database = app.state.database
    async with database.session() as session:
        slow = await DocumentRepository(session).claim_next(LEASE)
        await session.commit()
    assert slow is not None
    await run_sql(app, "UPDATE documents SET next_attempt_at = now()")  # lease ran out
    async with database.session() as session:
        fast = await DocumentRepository(session).claim_next(LEASE)
        await session.commit()
    assert fast is not None

    async with database.session() as session:
        slow_saved = await DocumentRepository(session).mark_ready(
            slow, "old", ["old"], [FakeEmbedder.vector("old")]
        )
        fast_saved = await DocumentRepository(session).mark_ready(
            fast, "new", ["new"], [FakeEmbedder.vector("new")]
        )
        await session.commit()

    assert (slow_saved, fast_saved) == (False, True)
    assert await query_value(app, "SELECT text FROM documents") == "new"


async def test_simultaneous_workers_never_claim_the_same_job(
    app: FastAPI, client: AsyncClient
) -> None:
    headers = bearer(await create_account(client))
    for i in range(8):
        await client.post(
            "/v1/documents/text",
            json={"kind": "resume", "title": "CV", "text": f"resume {i}"},
            headers=headers,
        )
    database: Database = app.state.database

    async def claim() -> str | None:
        async with database.session() as session:
            document = await DocumentRepository(session).claim_next(LEASE)
            await session.commit()
        return str(document.id) if document else None

    claimed = await asyncio.gather(*(claim() for _ in range(12)))

    ids = [c for c in claimed if c is not None]
    assert len(ids) == 8
    assert len(set(ids)) == 8  # nobody got a job twice


async def test_worker_processes_the_queue_until_stopped(
    app: FastAPI, client: AsyncClient, processor: DocumentProcessor
) -> None:
    document_id = await queue_document(client)
    stop = asyncio.Event()
    task = asyncio.create_task(Worker(processor, poll_seconds=0.05).run(stop))

    for _ in range(100):
        if (await status_of(app, document_id))[0] == "ready":
            break
        await asyncio.sleep(0.05)
    stop.set()
    await asyncio.wait_for(task, timeout=2)

    assert (await status_of(app, document_id))[0] == "ready"
