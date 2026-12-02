from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from ai_agent.modules.documents.models import Document, DocumentChunk


@dataclass(frozen=True)
class ChunkMatch:
    document_id: UUID
    ordinal: int
    text: str
    score: float  # cosine similarity: 1 = same direction, 0 = unrelated


class DocumentRepository:
    """
    All SQL for documents and their chunks. Queue updates use the database clock (now()),
    so every worker agrees on the time.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self,
        *,
        user_id: UUID,
        kind: str,
        title: str,
        filename: str | None,
        content_type: str,
        size_bytes: int,
        sha256: bytes,
    ) -> Document | None:
        """None if this user already has this exact file as this kind (the unique index decides)."""
        statement = (
            pg_insert(Document)
            .values(
                user_id=user_id,
                kind=kind,
                title=title,
                filename=filename,
                content_type=content_type,
                size_bytes=size_bytes,
                sha256=sha256,
            )
            .on_conflict_do_nothing(
                index_elements=[Document.user_id, Document.kind, Document.sha256]
            )
            .returning(Document)
        )
        return (await self._session.scalars(statement)).one_or_none()

    async def get_by_hash(
        self, user_id: UUID, kind: str, sha256: bytes
    ) -> Document | None:
        return await self._session.scalar(
            select(Document).where(
                Document.user_id == user_id,
                Document.kind == kind,
                Document.sha256 == sha256,
            )
        )

    async def get_for_user(self, document_id: UUID, user_id: UUID) -> Document | None:
        """The owner check is part of the query: another user's id finds nothing."""
        return await self._session.scalar(
            select(Document).where(
                Document.id == document_id, Document.user_id == user_id
            )
        )

    async def list_for_user(
        self, user_id: UUID, kind: str | None, limit: int, offset: int
    ) -> list[Document]:
        statement = select(Document).where(Document.user_id == user_id)
        if kind is not None:
            statement = statement.where(Document.kind == kind)
        # uuidv7 ids sort by creation time: newest first.
        statement = statement.order_by(Document.id.desc()).limit(limit).offset(offset)
        return list(await self._session.scalars(statement))

    async def delete(self, document_id: UUID) -> None:
        await self._session.execute(delete(Document).where(Document.id == document_id))

    # --- queue ---

    async def claim_next(self, lease: timedelta) -> Document | None:
        """
        Takes the next due job and leases it to this worker. Due = pending and its time has
        come, or processing whose lease ran out (the worker died).

        FOR UPDATE SKIP LOCKED: a row another worker is claiming right now is skipped, not
        waited for, so two workers never get the same job.
        """
        due = (
            select(Document.id)
            .where(
                Document.status.in_(("pending", "processing")),
                Document.next_attempt_at <= func.now(),
            )
            .order_by(Document.next_attempt_at)
            .limit(1)
            .with_for_update(skip_locked=True)
            .scalar_subquery()
        )
        statement = (
            update(Document)
            .where(Document.id == due)
            .values(
                status="processing",
                attempts=Document.attempts + 1,
                next_attempt_at=func.now() + lease,
            )
            .returning(Document)
        )
        return (await self._session.scalars(statement)).one_or_none()

    async def mark_ready(
        self,
        document: Document,
        text: str,
        chunks: list[str],
        vectors: list[list[float]],
    ) -> bool:
        """
        Saves the result, if this worker still holds the job. `attempts` acts as a fencing
        token: if the lease ran out and another worker re-claimed the job, attempts went up
        and this update matches nothing, so a slow worker can't overwrite a newer result.
        """
        if not await self._finish(
            document,
            status="ready",
            text=text,
            chunk_count=len(chunks),
            failure_code=None,
            processed_at=func.now(),
        ):
            return False
        await self._session.execute(
            delete(DocumentChunk).where(DocumentChunk.document_id == document.id)
        )
        if chunks:
            await self._session.execute(
                insert(DocumentChunk),
                [
                    {
                        "document_id": document.id,
                        "ordinal": ordinal,
                        "text": chunk,
                        "embedding": vector,
                    }
                    for ordinal, (chunk, vector) in enumerate(
                        zip(chunks, vectors, strict=True)
                    )
                ],
            )
        return True

    async def mark_failed(self, document: Document, failure_code: str) -> bool:
        return await self._finish(
            document,
            status="failed",
            failure_code=failure_code,
            processed_at=func.now(),
        )

    async def retry_later(self, document: Document, delay: timedelta) -> bool:
        return await self._finish(
            document, status="pending", next_attempt_at=func.now() + delay
        )

    async def _finish(self, document: Document, **values: object) -> bool:
        statement = (
            update(Document)
            .where(
                Document.id == document.id,
                Document.status == "processing",
                Document.attempts == document.attempts,
            )
            .values(**values)
            .returning(Document.id)
        )
        return (await self._session.scalar(statement)) is not None

    # --- search ---

    async def search(
        self, document_ids: list[UUID], query_vector: list[float], limit: int
    ) -> list[ChunkMatch]:
        """The chunks closest in meaning to the query, best first."""
        distance = DocumentChunk.embedding.cosine_distance(query_vector)
        statement = (
            select(
                DocumentChunk.document_id,
                DocumentChunk.ordinal,
                DocumentChunk.text,
                distance.label("distance"),
            )
            .where(DocumentChunk.document_id.in_(document_ids))
            .order_by(distance)
            .limit(limit)
        )
        rows = await self._session.execute(statement)
        return [
            ChunkMatch(
                document_id=row.document_id,
                ordinal=row.ordinal,
                text=row.text,
                score=1 - float(row.distance),
            )
            for row in rows
        ]
