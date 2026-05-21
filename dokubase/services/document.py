"""Document service — upload validation and async processing dispatch.

The upload flow:
1. Validate file type and size
2. Compute SHA-256 checksum for dedup
3. Persist the raw content and metadata with status='pending'
4. Dispatch Celery task for chunking + embedding (async)
5. Return immediately — client polls status via GET /documents/{id}
"""

from __future__ import annotations

import hashlib
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from dokubase.core.config import get_settings
from dokubase.core.exceptions import ConflictError, NotFoundError, UnsupportedDocumentType
from dokubase.models.document import Document
from dokubase.repositories.document import DocumentChunkRepository, DocumentRepository
from dokubase.schemas.document import DocumentChunkRead, DocumentRead

# MIME types that have registered chunkers
SUPPORTED_MIME_TYPES = frozenset(
    {
        "text/plain",
        "text/markdown",
        "text/x-markdown",
        "application/pdf",
        "application/octet-stream",
    }
)


class DocumentService:
    def __init__(self, session: AsyncSession, namespace_id: int) -> None:
        self._session = session
        self._namespace_id = namespace_id
        self._doc_repo = DocumentRepository(session, namespace_id)
        self._chunk_repo = DocumentChunkRepository(session, namespace_id)
        self._settings = get_settings()

    async def upload(
        self,
        *,
        filename: str,
        mime_type: str,
        content: bytes,
        metadata: dict | None = None,
    ) -> DocumentRead:
        """Validate, persist, and dispatch processing for a document."""
        if mime_type not in SUPPORTED_MIME_TYPES:
            raise UnsupportedDocumentType(
                f"MIME type '{mime_type}' is not supported. "
                f"Supported: {', '.join(sorted(SUPPORTED_MIME_TYPES))}"
            )

        max_bytes = self._settings.max_upload_size_mb * 1024 * 1024
        if len(content) > max_bytes:
            raise UnsupportedDocumentType(
                f"File exceeds maximum upload size of {self._settings.max_upload_size_mb}MB"
            )

        checksum = hashlib.sha256(content).hexdigest()

        existing = await self._doc_repo.get_by_checksum(checksum)
        if existing is not None:
            raise ConflictError(
                f"Document with checksum '{checksum[:12]}...' already exists "
                f"in this namespace (filename: {existing.filename})"
            )

        raw_text = content.decode("utf-8", errors="replace") if mime_type != "application/pdf" else ""

        doc = Document(
            namespace_id=self._namespace_id,
            filename=filename,
            mime_type=mime_type,
            file_size_bytes=len(content),
            status="pending",
            raw_content=raw_text,
            checksum_sha256=checksum,
            metadata_=metadata or {},
        )
        doc = await self._doc_repo.create(doc)

        # Dispatch async processing — import here to avoid circular deps
        from dokubase.worker.tasks.process_document import process_document_task

        process_document_task.delay(
            document_id=doc.id,
            namespace_id=self._namespace_id,
            content_bytes=content.hex(),  # Serialize bytes as hex for JSON
            mime_type=mime_type,
        )

        return DocumentRead.model_validate(doc)

    async def get_document(self, public_id: uuid.UUID) -> DocumentRead:
        doc = await self._doc_repo.get_by_public_id(public_id)
        if doc is None:
            raise NotFoundError(f"Document '{public_id}' not found")
        return DocumentRead.model_validate(doc)

    async def list_documents(
        self, *, offset: int = 0, limit: int = 20
    ) -> tuple[list[DocumentRead], int]:
        items, total = await self._doc_repo.list_all(offset=offset, limit=limit)
        return [DocumentRead.model_validate(d) for d in items], total

    async def get_chunks(self, public_id: uuid.UUID) -> list[DocumentChunkRead]:
        doc = await self._doc_repo.get_by_public_id(public_id)
        if doc is None:
            raise NotFoundError(f"Document '{public_id}' not found")
        chunks = await self._chunk_repo.list_by_document(doc.id)
        return [DocumentChunkRead.model_validate(c) for c in chunks]

    async def delete_document(self, public_id: uuid.UUID) -> None:
        doc = await self._doc_repo.get_by_public_id(public_id)
        if doc is None:
            raise NotFoundError(f"Document '{public_id}' not found")
        await self._doc_repo.delete(doc)
