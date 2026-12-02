from datetime import timedelta
from functools import lru_cache
from typing import Annotated

from fastapi import Depends

from ai_agent.api.dependencies import (
    RateLimiterDep,
    SessionDep,
    SettingsDep,
    get_database,
    get_openai_client,
)
from ai_agent.core.config import Settings, get_settings
from ai_agent.core.storage import FileStorage, LocalFileStorage
from ai_agent.db.database import Database
from ai_agent.llm.embeddings import Embedder
from ai_agent.llm.openai_compatible import OpenAICompatibleEmbedder
from ai_agent.modules.auth import CurrentUserId
from ai_agent.modules.documents.chunking import TextChunker
from ai_agent.modules.documents.models import EMBEDDING_DIMENSIONS
from ai_agent.modules.documents.parsing import DocumentParser
from ai_agent.modules.documents.processor import DocumentProcessor
from ai_agent.modules.documents.reader import DocumentReader
from ai_agent.modules.documents.repository import DocumentRepository
from ai_agent.modules.documents.service import DocumentService


@lru_cache
def get_embedder() -> Embedder:
    return OpenAICompatibleEmbedder(
        get_openai_client(), get_settings().embedding_model, EMBEDDING_DIMENSIONS
    )


@lru_cache
def get_file_storage() -> FileStorage:
    return LocalFileStorage(get_settings().storage_dir)


@lru_cache
def get_document_parser() -> DocumentParser:
    settings = get_settings()
    return DocumentParser(
        max_pages=settings.document_max_pages, max_chars=settings.document_max_chars
    )


def get_document_service(
    session: SessionDep,
    settings: SettingsDep,
    storage: Annotated[FileStorage, Depends(get_file_storage)],
    parser: Annotated[DocumentParser, Depends(get_document_parser)],
) -> DocumentService:
    return DocumentService(
        session=session,
        documents=DocumentRepository(session),
        storage=storage,
        parser=parser,
        max_bytes=settings.document_max_bytes,
    )


def get_document_reader(
    database: Annotated[Database, Depends(get_database)],
    embedder: Annotated[Embedder, Depends(get_embedder)],
) -> DocumentReader:
    return DocumentReader(database, embedder)


async def limit_uploads(
    user_id: CurrentUserId, rate_limiter: RateLimiterDep, settings: SettingsDep
) -> None:
    """Uploads cost storage and embedding calls, so they get a lower limit than other requests."""
    await rate_limiter.hit(
        f"upload:{user_id}", settings.document_upload_rate_limit_per_minute
    )


def build_document_processor(
    database: Database, embedder: Embedder, settings: Settings
) -> DocumentProcessor:
    """Used by the worker process (and tests), which have no request to depend on."""
    return DocumentProcessor(
        database=database,
        storage=get_file_storage(),
        parser=get_document_parser(),
        chunker=TextChunker(),
        embedder=embedder,
        lease=timedelta(seconds=settings.job_lease_seconds),
        max_attempts=settings.job_max_attempts,
        retry_base_seconds=settings.job_retry_base_seconds,
        retry_max_seconds=settings.job_retry_max_seconds,
    )


DocumentServiceDep = Annotated[DocumentService, Depends(get_document_service)]
DocumentReaderDep = Annotated[DocumentReader, Depends(get_document_reader)]
