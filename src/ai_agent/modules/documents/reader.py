from dataclasses import dataclass
from uuid import UUID

from ai_agent.db.database import Database
from ai_agent.llm.embeddings import Embedder
from ai_agent.modules.documents.errors import (
    DocumentNotFoundError,
    DocumentNotReadyError,
)
from ai_agent.modules.documents.models import Document
from ai_agent.modules.documents.repository import ChunkMatch, DocumentRepository


@dataclass(frozen=True)
class ReadyDocument:
    id: UUID
    kind: str
    title: str
    text: str


class DocumentReader:
    """
    Read access to a user's processed documents, for search and for other modules
    (the interviewer). Each call opens and closes its own short session, so a caller
    in the middle of a long model call never holds a database connection.
    """

    def __init__(self, database: Database, embedder: Embedder) -> None:
        self._database = database
        self._embedder = embedder

    async def get_ready(self, user_id: UUID, document_id: UUID) -> ReadyDocument:
        """Raises DocumentNotFoundError (missing, or not this user's) or DocumentNotReadyError."""
        async with self._database.session() as session:
            document = await DocumentRepository(session).get_for_user(
                document_id, user_id
            )
        ready = self._ensure_ready(document)
        return ReadyDocument(
            id=ready.id, kind=ready.kind, title=ready.title, text=ready.text or ""
        )

    async def search(
        self, user_id: UUID, document_id: UUID, query: str, limit: int
    ) -> list[ChunkMatch]:
        """The document's chunks closest in meaning to `query`, best first."""
        async with self._database.session() as session:
            document = await DocumentRepository(session).get_for_user(
                document_id, user_id
            )
        self._ensure_ready(document)
        # The embedding call happens with no session open.
        [query_vector] = await self._embedder.embed([query])
        async with self._database.session() as session:
            return await DocumentRepository(session).search(
                [document_id], query_vector, limit
            )

    def _ensure_ready(self, document: Document | None) -> Document:
        if document is None:
            raise DocumentNotFoundError("not found or not owned")
        if document.status != "ready":
            raise DocumentNotReadyError(f"status {document.status}")
        return document
