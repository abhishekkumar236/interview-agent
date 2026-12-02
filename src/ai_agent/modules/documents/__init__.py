"""Resumes and job descriptions: upload, processing into searchable chunks, search, delete."""

from ai_agent.modules.documents.dependencies import (
    DocumentReaderDep,
    DocumentServiceDep,
    build_document_processor,
)
from ai_agent.modules.documents.errors import (
    DocumentNotFoundError,
    DocumentNotReadyError,
)
from ai_agent.modules.documents.reader import DocumentReader, ReadyDocument
from ai_agent.modules.documents.router import router

__all__ = [
    "DocumentNotFoundError",
    "DocumentNotReadyError",
    "DocumentReader",
    "DocumentReaderDep",
    "DocumentServiceDep",
    "ReadyDocument",
    "build_document_processor",
    "router",
]
