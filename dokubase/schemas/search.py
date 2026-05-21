"""Search request/response schemas.

Supports three search modes:
- ``vector``   — pure cosine similarity on embeddings
- ``keyword``  — BM25 full-text search on tsvector
- ``hybrid``   — RRF fusion of vector + keyword (default)
"""

from __future__ import annotations

import uuid
from enum import Enum

from pydantic import BaseModel, Field

from dokubase.schemas.common import OrmBase


class SearchMode(str, Enum):
    VECTOR = "vector"
    KEYWORD = "keyword"
    HYBRID = "hybrid"


class SearchRequest(BaseModel):
    """POST /search — semantic, keyword, or hybrid search."""

    query: str = Field(..., min_length=1, max_length=4096)
    mode: SearchMode = Field(default=SearchMode.HYBRID)
    top_k: int = Field(default=10, ge=1, le=100)
    min_score: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0,
        description="Minimum relevance score (0-1). Results below are excluded.",
    )
    document_ids: list[uuid.UUID] | None = Field(
        default=None,
        description="Optional filter — only search within these documents.",
    )


class SearchHit(OrmBase):
    """Single search result with relevance score."""

    chunk_index: int
    content: str
    token_count: int
    score: float = Field(..., description="Relevance score, higher is better.")
    document_public_id: uuid.UUID
    document_filename: str
    metadata: dict


class SearchResponse(BaseModel):
    """Top-level search response."""

    query: str
    mode: SearchMode
    total_hits: int
    hits: list[SearchHit]
