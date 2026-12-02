import hashlib
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from ai_agent.core.storage import FileStorage
from ai_agent.llm.embeddings import Embedder
from ai_agent.modules.documents.errors import (
    DocumentNotFoundError,
    DocumentNotReadyError,
    DocumentTooLargeError,
    EmptyDocumentError,
    UnsupportedFileTypeError,
    UploadConflictError,
)
from ai_agent.modules.documents.models import Document
from ai_agent.modules.documents.parsing import DocumentParser
from ai_agent.modules.documents.repository import ChunkMatch, DocumentRepository


class DocumentService:
    """
    The user-facing side: upload, list, get, delete, search. Processing happens later,
    in the worker (DocumentProcessor), so uploads return at once.
    """

    def __init__(
        self,
        session: AsyncSession,
        documents: DocumentRepository,
        storage: FileStorage,
        parser: DocumentParser,
        embedder: Embedder,
        max_bytes: int,
    ) -> None:
        self._session = session
        self._documents = documents
        self._storage = storage
        self._parser = parser
        self._embedder = embedder
        self._max_bytes = max_bytes

    async def upload(
        self,
        user_id: UUID,
        kind: str,
        title: str,
        filename: str | None,
        data: bytes,
    ) -> tuple[Document, bool]:
        """
        Saves the file and queues it. Returns (document, created). Uploading the same file
        again as the same kind returns the existing document with created=False, so a client
        retry after a timeout doesn't make a duplicate.
        """
        if not data:
            raise EmptyDocumentError("no bytes")
        if len(data) > self._max_bytes:
            raise DocumentTooLargeError(f"{len(data)} bytes")
        content_type = self._parser.content_type(data)
        if content_type is None:
            raise UnsupportedFileTypeError("unrecognised bytes")

        sha256 = hashlib.sha256(data).digest()
        document = await self._documents.create(
            user_id=user_id,
            kind=kind,
            title=title,
            filename=filename,
            content_type=content_type,
            size_bytes=len(data),
            sha256=sha256,
        )
        if document is None:
            existing = await self._documents.get_by_hash(user_id, kind, sha256)
            if existing is None:  # deleted between our insert and this read
                raise UploadConflictError("duplicate vanished")
            return existing, False

        # The row isn't committed yet, so the worker can't see it before the file exists.
        # If saving the file fails, the exception rolls the row back.
        await self._storage.save(document.storage_key, data)
        await self._session.commit()
        return document, True

    async def list_for_user(
        self, user_id: UUID, kind: str | None, limit: int, offset: int
    ) -> tuple[list[Document], bool]:
        """One extra row is fetched to know whether there is another page."""
        rows = await self._documents.list_for_user(user_id, kind, limit + 1, offset)
        return rows[:limit], len(rows) > limit

    async def get(self, user_id: UUID, document_id: UUID) -> Document:
        document = await self._documents.get_for_user(document_id, user_id)
        if document is None:
            raise DocumentNotFoundError("not found or not owned")
        return document

    async def delete(self, user_id: UUID, document_id: UUID) -> None:
        """
        File first, then the row. If deleting the row fails, the user retries and both
        steps run again harmlessly. The other order could leave an orphaned file with
        personal data that nothing points to.
        """
        document = await self.get(user_id, document_id)
        await self._storage.delete(document.storage_key)
        # The chunks go with it (ON DELETE CASCADE).
        await self._documents.delete(document.id)
        await self._session.commit()

    async def delete_all_files(self, user_id: UUID) -> None:
        """For account deletion: the rows go with the user (cascade), the files go here."""
        await self._storage.delete_prefix(f"documents/{user_id}")

    async def search(
        self, user_id: UUID, document_id: UUID, query: str, limit: int
    ) -> list[ChunkMatch]:
        document = await self.get(user_id, document_id)
        if document.status != "ready":
            raise DocumentNotReadyError(f"status {document.status}")
        [query_vector] = await self._embedder.embed([query])
        return await self._documents.search([document.id], query_vector, limit)
