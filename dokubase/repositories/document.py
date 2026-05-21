"""Document and chunk repositories.

Documents are namespace-scoped. Duplicate detection uses a composite
unique index on (namespace_id, checksum_sha256).
"""

from __future__ import annotations

import uuid
from typing import Sequence

from sqlalchemy import select

from dokubase.models.document import Document, DocumentChunk
from dokubase.repositories.base import NamespaceScopedRepository


class DocumentRepository(NamespaceScopedRepository[Document]):
    model = Document

    async def get_by_public_id(self, public_id: uuid.UUID) -> Document | None:
        stmt = select(Document).where(
            Document.public_id == public_id,
            Document.namespace_id == self.namespace_id,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_checksum(self, checksum: str) -> Document | None:
        stmt = select(Document).where(
            Document.checksum_sha256 == checksum,
            Document.namespace_id == self.namespace_id,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_by_status(
        self, status: str, *, offset: int = 0, limit: int = 20
    ) -> Sequence[Document]:
        stmt = (
            select(Document)
            .where(
                Document.namespace_id == self.namespace_id,
                Document.status == status,
            )
            .order_by(Document.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()


class DocumentChunkRepository(NamespaceScopedRepository[DocumentChunk]):
    model = DocumentChunk

    async def list_by_document(self, document_id: int) -> Sequence[DocumentChunk]:
        stmt = (
            select(DocumentChunk)
            .where(
                DocumentChunk.document_id == document_id,
                DocumentChunk.namespace_id == self.namespace_id,
            )
            .order_by(DocumentChunk.chunk_index)
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def bulk_create(self, chunks: list[DocumentChunk]) -> None:
        """Insert many chunks in a single flush — used by the processing pipeline."""
        self.session.add_all(chunks)
        await self.session.flush()
