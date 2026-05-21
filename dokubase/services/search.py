"""Search service — orchestrates embedding + retrieval for all search modes.

The service receives the raw query string, embeds it (for vector/hybrid),
delegates to the search repository, and maps results to response schemas.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from dokubase.core.config import get_settings
from dokubase.repositories.search import SearchRepository
from dokubase.schemas.search import SearchHit, SearchMode, SearchRequest, SearchResponse
from dokubase.services.embedding import EmbeddingProvider


class SearchService:
    def __init__(
        self,
        session: AsyncSession,
        namespace_id: int,
        embedding_provider: EmbeddingProvider,
    ) -> None:
        self._repo = SearchRepository(session, namespace_id)
        self._embedder = embedding_provider
        self._settings = get_settings()

    async def search(self, request: SearchRequest) -> SearchResponse:
        """Execute a search in the requested mode and return scored hits."""
        top_k = request.top_k
        min_score = request.min_score
        doc_ids = request.document_ids

        if request.mode == SearchMode.VECTOR:
            embedding = self._embedder.embed([request.query])[0]
            raw_hits = await self._repo.vector_search(
                embedding, top_k=top_k, min_score=min_score, document_ids=doc_ids
            )

        elif request.mode == SearchMode.KEYWORD:
            raw_hits = await self._repo.keyword_search(
                request.query, top_k=top_k, min_score=min_score, document_ids=doc_ids
            )

        elif request.mode == SearchMode.HYBRID:
            embedding = self._embedder.embed([request.query])[0]
            rrf_k = self._settings.search_rrf_k
            raw_hits = await self._repo.hybrid_search(
                embedding,
                request.query,
                top_k=top_k,
                rrf_k=rrf_k,
                min_score=min_score,
                document_ids=doc_ids,
            )

        else:
            raw_hits = []

        hits = [
            SearchHit(
                chunk_index=h["chunk_index"],
                content=h["content"],
                token_count=h["token_count"],
                score=round(float(h["score"]), 6),
                document_public_id=h["document_public_id"],
                document_filename=h["document_filename"],
                metadata=h.get("chunk_metadata") or {},
            )
            for h in raw_hits
        ]

        return SearchResponse(
            query=request.query,
            mode=request.mode,
            total_hits=len(hits),
            hits=hits,
        )
