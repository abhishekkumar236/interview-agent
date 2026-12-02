"""Resumes and job descriptions: upload, processing into searchable chunks, search, delete."""

from ai_agent.modules.documents.dependencies import (
    DocumentServiceDep,
    build_document_processor,
)
from ai_agent.modules.documents.router import router

__all__ = ["DocumentServiceDep", "build_document_processor", "router"]
