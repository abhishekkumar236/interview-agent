import re
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Form, Query, Response, UploadFile

from ai_agent.api.dependencies import SettingsDep
from ai_agent.modules.auth import CurrentUserId
from ai_agent.modules.documents.dependencies import (
    DocumentReaderDep,
    DocumentServiceDep,
    limit_uploads,
)
from ai_agent.modules.documents.schemas import (
    DocumentDetailResponse,
    DocumentKind,
    DocumentListResponse,
    DocumentResponse,
    SearchResponse,
    SearchResult,
    TextDocumentRequest,
)

router = APIRouter(prefix="/v1/documents", tags=["documents"])


@router.post(
    "",
    status_code=202,
    responses={
        200: {"description": "This exact file was already uploaded as this kind"}
    },
    dependencies=[Depends(limit_uploads)],
)
async def upload_document(
    file: UploadFile,
    kind: Annotated[DocumentKind, Form()],
    user_id: CurrentUserId,
    documents: DocumentServiceDep,
    settings: SettingsDep,
    response: Response,
    title: Annotated[str | None, Form(min_length=1, max_length=200)] = None,
) -> DocumentResponse:
    """Upload a PDF, DOCX or text file (max DOCUMENT_MAX_BYTES). Returns at once; poll for status."""
    # One byte over the limit is enough to know it's too large, without reading it all.
    data = await file.read(settings.document_max_bytes + 1)
    filename = _clean_filename(file.filename)
    document, created = await documents.upload(
        user_id, kind, title or filename or "Untitled", filename, data
    )
    if not created:
        response.status_code = 200
    return DocumentResponse.model_validate(document)


@router.post(
    "/text",
    status_code=202,
    responses={200: {"description": "This exact text was already added as this kind"}},
    dependencies=[Depends(limit_uploads)],
)
async def add_text_document(
    body: TextDocumentRequest,
    user_id: CurrentUserId,
    documents: DocumentServiceDep,
    response: Response,
) -> DocumentResponse:
    """Paste a document (usually a job description) instead of uploading a file."""
    document, created = await documents.upload(
        user_id, body.kind, body.title, None, body.text.encode()
    )
    if not created:
        response.status_code = 200
    return DocumentResponse.model_validate(document)


@router.get("")
async def list_documents(
    user_id: CurrentUserId,
    documents: DocumentServiceDep,
    kind: DocumentKind | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=10_000)] = 0,
) -> DocumentListResponse:
    items, has_more = await documents.list_for_user(user_id, kind, limit, offset)
    return DocumentListResponse(
        items=[DocumentResponse.model_validate(item) for item in items],
        limit=limit,
        offset=offset,
        has_more=has_more,
    )


@router.get("/{document_id}")
async def get_document(
    document_id: UUID, user_id: CurrentUserId, documents: DocumentServiceDep
) -> DocumentDetailResponse:
    return DocumentDetailResponse.model_validate(
        await documents.get(user_id, document_id)
    )


@router.delete("/{document_id}", status_code=204)
async def delete_document(
    document_id: UUID, user_id: CurrentUserId, documents: DocumentServiceDep
) -> Response:
    """Deletes the file, its text and its chunks."""
    await documents.delete(user_id, document_id)
    return Response(status_code=204)


@router.get("/{document_id}/search")
async def search_document(
    document_id: UUID,
    user_id: CurrentUserId,
    reader: DocumentReaderDep,
    q: Annotated[str, Query(min_length=1, max_length=500)],
    limit: Annotated[int, Query(ge=1, le=20)] = 5,
) -> SearchResponse:
    """The parts of the document closest in meaning to `q`. The interviewer (M3) uses the same search."""
    matches = await reader.search(user_id, document_id, q, limit)
    return SearchResponse(
        results=[
            SearchResult(ordinal=m.ordinal, text=m.text, score=round(m.score, 4))
            for m in matches
        ]
    )


def _clean_filename(raw: str | None) -> str | None:
    """'C:\\Users\\asha\\CV (final).pdf' -> 'CV (final).pdf'. Only shown back to its owner."""
    if not raw:
        return None
    name = re.split(r"[\\/]", raw)[-1]
    name = "".join(ch for ch in name if ch.isprintable()).strip()
    return name[:255] or None
