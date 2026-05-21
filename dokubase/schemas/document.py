"""Document upload and retrieval schemas.

Upload accepts a file via multipart/form-data. The response shows
processing status and chunk count once complete.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from dokubase.schemas.common import OrmBase


class DocumentUploadMeta(BaseModel):
    """Optional metadata sent alongside the file upload."""

    metadata: dict | None = Field(default=None, description="Arbitrary JSON metadata.")


class DocumentRead(OrmBase):
    """Public representation of a document."""

    public_id: uuid.UUID
    filename: str
    mime_type: str
    file_size_bytes: int
    status: str
    chunk_count: int
    error_message: str | None
    checksum_sha256: str
    metadata_: dict = Field(alias="metadata_", serialization_alias="metadata")
    created_at: datetime
    updated_at: datetime
    processed_at: datetime | None


class DocumentChunkRead(OrmBase):
    """Individual chunk from a processed document."""

    chunk_index: int
    content: str
    token_count: int
    metadata_: dict = Field(alias="metadata_", serialization_alias="metadata")
    created_at: datetime
