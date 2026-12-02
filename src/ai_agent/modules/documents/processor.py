import asyncio
import logging
import random
from datetime import timedelta

from ai_agent.core.storage import FileStorage
from ai_agent.db.database import Database
from ai_agent.llm.embeddings import Embedder
from ai_agent.llm.provider import LLMError
from ai_agent.modules.documents.chunking import TextChunker
from ai_agent.modules.documents.errors import UnreadableDocumentError
from ai_agent.modules.documents.models import Document
from ai_agent.modules.documents.parsing import DocumentParser
from ai_agent.modules.documents.repository import DocumentRepository

logger = logging.getLogger(__name__)


class DocumentProcessor:
    """
    Does one queued job: file -> text -> chunks -> vectors -> "ready".

    Three short transactions, never one long one: claim (commit), then the slow work with
    no transaction open (reading, parsing, calling Gemini), then save the result (commit).
    A transaction held open during a Gemini call would hold row locks for seconds.
    """

    def __init__(
        self,
        database: Database,
        storage: FileStorage,
        parser: DocumentParser,
        chunker: TextChunker,
        embedder: Embedder,
        lease: timedelta,
        max_attempts: int,
        retry_base_seconds: float,
        retry_max_seconds: float,
    ) -> None:
        self._database = database
        self._storage = storage
        self._parser = parser
        self._chunker = chunker
        self._embedder = embedder
        self._lease = lease
        self._max_attempts = max_attempts
        self._retry_base_seconds = retry_base_seconds
        self._retry_max_seconds = retry_max_seconds

    async def process_next(self) -> bool:
        """Claims and processes one due document. Returns False if nothing was due."""
        async with self._database.session() as session:
            document = await DocumentRepository(session).claim_next(self._lease)
            await session.commit()
        if document is None:
            return False

        log = {"document_id": str(document.id), "attempt": document.attempts}
        try:
            data = await self._storage.read(document.storage_key)
            text = await asyncio.to_thread(
                self._parser.extract_text, data, document.content_type
            )
            chunks = self._chunker.split(text)
            vectors = await self._embedder.embed(chunks)
        except FileNotFoundError:
            logger.warning("document file missing", extra=log)
            await self._fail(document, "file_missing")
        except UnreadableDocumentError as exc:
            logger.info("document unreadable", extra={**log, "code": exc.code})
            await self._fail(document, exc.code)
        except LLMError as exc:  # Gemini slow, busy or down: worth trying again later
            logger.warning(
                "embedding failed", extra={**log, "error": type(exc).__name__}
            )
            await self._retry_or_fail(document)
        except (
            Exception
        ):  # a bug: retry (a fix may be deployed), with the stack trace logged
            logger.exception("document processing crashed", extra=log)
            await self._retry_or_fail(document)
        else:
            await self._save(document, text, chunks, vectors)
        return True

    async def _save(
        self,
        document: Document,
        text: str,
        chunks: list[str],
        vectors: list[list[float]],
    ) -> None:
        async with self._database.session() as session:
            saved = await DocumentRepository(session).mark_ready(
                document, text, chunks, vectors
            )
            await session.commit()
        if saved:
            logger.info(
                "document ready",
                extra={"document_id": str(document.id), "chunks": len(chunks)},
            )
        else:
            logger.warning(
                "lease lost; result dropped", extra={"document_id": str(document.id)}
            )

    async def _fail(self, document: Document, failure_code: str) -> None:
        async with self._database.session() as session:
            await DocumentRepository(session).mark_failed(document, failure_code)
            await session.commit()

    async def _retry_or_fail(self, document: Document) -> None:
        if document.attempts >= self._max_attempts:
            await self._fail(document, "processing_failed")
            return
        async with self._database.session() as session:
            await DocumentRepository(session).retry_later(
                document, self._backoff(document.attempts)
            )
            await session.commit()

    def _backoff(self, attempt: int) -> timedelta:
        """
        Exponential with jitter: attempt 1 -> 2.5..5 s, 2 -> 5..10 s, 3 -> 10..20 s ...
        Jitter spreads retries out, so after an outage all jobs don't hit Gemini at once.
        """
        ceiling = min(
            self._retry_max_seconds, self._retry_base_seconds * 2 ** (attempt - 1)
        )
        return timedelta(seconds=ceiling * random.uniform(0.5, 1.0))
