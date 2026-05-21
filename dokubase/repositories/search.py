"""Search repository — vector, keyword, and hybrid (RRF) search.

All three search modes are raw SQL because SQLAlchemy has no native
support for pgvector's ``<=>`` operator or PostgreSQL's ``ts_rank``.
The repository owns the query; the service owns the business logic.

Each method returns ``(chunk, score)`` tuples sorted by relevance.
"""

from __future__ import annotations

import uuid

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


class SearchRepository:
    """Thin query layer over pgvector cosine + tsvector full-text search."""

    def __init__(self, session: AsyncSession, namespace_id: int) -> None:
        self.session = session
        self.namespace_id = namespace_id

    async def vector_search(
        self,
        embedding: list[float],
        *,
        top_k: int = 10,
        min_score: float = 0.0,
        document_ids: list[uuid.UUID] | None = None,
    ) -> list[dict]:
        """Cosine similarity search on chunk embeddings.

        pgvector's ``<=>`` operator returns cosine *distance* (0 = identical).
        We convert to similarity: ``1 - distance``.
        """
        doc_filter = ""
        params: dict = {
            "embedding": str(embedding),
            "namespace_id": self.namespace_id,
            "top_k": top_k,
            "min_score": min_score,
        }
        if document_ids:
            doc_filter = "AND d.public_id = ANY(:doc_ids)"
            params["doc_ids"] = [str(uid) for uid in document_ids]

        sql = text(f"""
            SELECT
                c.chunk_index,
                c.content,
                c.token_count,
                c.metadata AS chunk_metadata,
                d.public_id   AS document_public_id,
                d.filename    AS document_filename,
                1 - (c.embedding <=> CAST(:embedding AS vector)) AS score
            FROM document_chunks c
            JOIN documents d ON d.id = c.document_id
            WHERE c.namespace_id = :namespace_id
              {doc_filter}
              AND 1 - (c.embedding <=> CAST(:embedding AS vector)) >= :min_score
            ORDER BY c.embedding <=> CAST(:embedding AS vector)
            LIMIT :top_k
        """)
        result = await self.session.execute(sql, params)
        return [dict(row._mapping) for row in result]

    async def keyword_search(
        self,
        query: str,
        *,
        top_k: int = 10,
        min_score: float = 0.0,
        document_ids: list[uuid.UUID] | None = None,
    ) -> list[dict]:
        """BM25-style full-text search using PostgreSQL tsvector + ts_rank."""
        doc_filter = ""
        params: dict = {
            "query": query,
            "namespace_id": self.namespace_id,
            "top_k": top_k,
            "min_score": min_score,
        }
        if document_ids:
            doc_filter = "AND d.public_id = ANY(:doc_ids)"
            params["doc_ids"] = [str(uid) for uid in document_ids]

        sql = text(f"""
            SELECT
                c.chunk_index,
                c.content,
                c.token_count,
                c.metadata AS chunk_metadata,
                d.public_id   AS document_public_id,
                d.filename    AS document_filename,
                ts_rank(c.content_tsv, plainto_tsquery('english', :query)) AS score
            FROM document_chunks c
            JOIN documents d ON d.id = c.document_id
            WHERE c.namespace_id = :namespace_id
              AND c.content_tsv @@ plainto_tsquery('english', :query)
              {doc_filter}
              AND ts_rank(c.content_tsv, plainto_tsquery('english', :query)) >= :min_score
            ORDER BY score DESC
            LIMIT :top_k
        """)
        result = await self.session.execute(sql, params)
        return [dict(row._mapping) for row in result]

    async def hybrid_search(
        self,
        embedding: list[float],
        query: str,
        *,
        top_k: int = 10,
        rrf_k: int = 60,
        min_score: float = 0.0,
        document_ids: list[uuid.UUID] | None = None,
    ) -> list[dict]:
        """Reciprocal Rank Fusion (RRF) of vector + keyword results.

        RRF score = 1/(k + rank_vector) + 1/(k + rank_keyword)

        Fetches 2×top_k from each source to increase recall before fusion,
        then returns the top_k by fused score.
        """
        fetch_k = top_k * 2
        vector_hits = await self.vector_search(
            embedding, top_k=fetch_k, min_score=0.0, document_ids=document_ids
        )
        keyword_hits = await self.keyword_search(
            query, top_k=fetch_k, min_score=0.0, document_ids=document_ids
        )

        # Build rank maps keyed by (document_public_id, chunk_index)
        def _key(hit: dict) -> tuple:
            return (str(hit["document_public_id"]), hit["chunk_index"])

        vector_ranks: dict[tuple, int] = {}
        for rank, hit in enumerate(vector_hits, start=1):
            vector_ranks[_key(hit)] = rank

        keyword_ranks: dict[tuple, int] = {}
        for rank, hit in enumerate(keyword_hits, start=1):
            keyword_ranks[_key(hit)] = rank

        # Merge all unique hits
        all_hits: dict[tuple, dict] = {}
        for hit in vector_hits + keyword_hits:
            k = _key(hit)
            if k not in all_hits:
                all_hits[k] = hit

        # Compute RRF scores
        scored: list[dict] = []
        for k, hit in all_hits.items():
            v_rank = vector_ranks.get(k, fetch_k + 1)
            kw_rank = keyword_ranks.get(k, fetch_k + 1)
            rrf_score = 1.0 / (rrf_k + v_rank) + 1.0 / (rrf_k + kw_rank)
            hit["score"] = rrf_score
            if rrf_score >= min_score:
                scored.append(hit)

        scored.sort(key=lambda h: h["score"], reverse=True)
        return scored[:top_k]
