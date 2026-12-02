from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

DocumentKind = Literal["resume", "job_description"]


class TextDocumentRequest(BaseModel):
    """A job description pasted as text instead of uploaded as a file."""

    model_config = ConfigDict(str_strip_whitespace=True)

    kind: DocumentKind
    title: str = Field(min_length=1, max_length=200, examples=["Sales Lead at Acme"])
    # The size limit (DOCUMENT_MAX_BYTES) is checked in the service, where config is known.
    text: str = Field(min_length=1)


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    kind: DocumentKind
    title: str
    filename: str | None
    content_type: str
    size_bytes: int
    # pending -> processing -> ready | failed. Poll GET /v1/documents/{id} until ready or failed.
    status: Literal["pending", "processing", "ready", "failed"]
    failure_code: str | None  # why it failed, e.g. "no_text_found" for a scanned PDF
    chunk_count: int | None
    created_at: datetime
    processed_at: datetime | None


class DocumentDetailResponse(DocumentResponse):
    text: str | None  # the extracted text, once ready


class DocumentListResponse(BaseModel):
    items: list[DocumentResponse]
    limit: int
    offset: int
    has_more: bool


class SearchResult(BaseModel):
    ordinal: int  # which chunk of the document
    text: str
    score: float  # 0..1, higher = closer in meaning


class SearchResponse(BaseModel):
    results: list[SearchResult]
