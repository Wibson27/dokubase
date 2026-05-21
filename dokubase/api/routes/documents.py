"""Document upload and retrieval routes.

Upload accepts multipart/form-data with a single file. Processing
happens asynchronously via Celery — the upload returns immediately
with status='pending'.

All endpoints are namespace-scoped via the X-API-Key header.
"""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from dokubase.api.deps import apply_rate_limit, get_session
from dokubase.models.namespace import ApiKey, Namespace
from dokubase.schemas.common import PaginatedResponse
from dokubase.schemas.document import DocumentChunkRead, DocumentRead
from dokubase.services.document import DocumentService

router = APIRouter(prefix="/documents", tags=["documents"])


def _doc_service(
    session: AsyncSession, namespace: Namespace
) -> DocumentService:
    return DocumentService(session, namespace.id)


@router.post("", status_code=202, response_model=DocumentRead)
async def upload_document(
    file: Annotated[UploadFile, File(description="Document to process")],
    session: Annotated[AsyncSession, Depends(get_session)],
    auth: Annotated[tuple[Namespace, ApiKey], Depends(apply_rate_limit)],
) -> DocumentRead:
    """Upload a document for async processing (chunking + embedding)."""
    namespace, _ = auth
    svc = _doc_service(session, namespace)

    content = await file.read()
    return await svc.upload(
        filename=file.filename or "untitled",
        mime_type=file.content_type or "application/octet-stream",
        content=content,
    )


@router.get("", response_model=PaginatedResponse[DocumentRead])
async def list_documents(
    session: Annotated[AsyncSession, Depends(get_session)],
    auth: Annotated[tuple[Namespace, ApiKey], Depends(apply_rate_limit)],
    offset: int = 0,
    limit: int = 20,
) -> PaginatedResponse[DocumentRead]:
    namespace, _ = auth
    svc = _doc_service(session, namespace)
    items, total = await svc.list_documents(offset=offset, limit=limit)
    return PaginatedResponse(items=items, total=total, offset=offset, limit=limit)


@router.get("/{document_id}", response_model=DocumentRead)
async def get_document(
    document_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
    auth: Annotated[tuple[Namespace, ApiKey], Depends(apply_rate_limit)],
) -> DocumentRead:
    namespace, _ = auth
    svc = _doc_service(session, namespace)
    return await svc.get_document(document_id)


@router.get("/{document_id}/chunks", response_model=list[DocumentChunkRead])
async def get_document_chunks(
    document_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
    auth: Annotated[tuple[Namespace, ApiKey], Depends(apply_rate_limit)],
) -> list[DocumentChunkRead]:
    namespace, _ = auth
    svc = _doc_service(session, namespace)
    return await svc.get_chunks(document_id)


@router.delete("/{document_id}", status_code=204)
async def delete_document(
    document_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
    auth: Annotated[tuple[Namespace, ApiKey], Depends(apply_rate_limit)],
) -> None:
    namespace, _ = auth
    svc = _doc_service(session, namespace)
    await svc.delete_document(document_id)
