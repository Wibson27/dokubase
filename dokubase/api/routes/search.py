"""Search route — semantic, keyword, or hybrid search.

The embedding for vector/hybrid search is computed on-the-fly in the
API process using a lightweight model. This avoids round-tripping
through Celery for the query embedding (the document embeddings are
pre-computed by the worker).

For the API-side embedding provider, we lazily load a shared instance
so the model is loaded once per API process, not per request.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from dokubase.api.deps import apply_rate_limit, get_session
from dokubase.core.config import get_settings
from dokubase.models.namespace import ApiKey, Namespace
from dokubase.schemas.search import SearchRequest, SearchResponse
from dokubase.services.embedding import SentenceTransformerProvider
from dokubase.services.search import SearchService

router = APIRouter(tags=["search"])

# Lazy singleton — loaded on first search request
_api_embedding_provider: SentenceTransformerProvider | None = None


def _get_embedding_provider() -> SentenceTransformerProvider:
    global _api_embedding_provider
    if _api_embedding_provider is None:
        settings = get_settings()
        _api_embedding_provider = SentenceTransformerProvider(
            settings.embedding_model_name
        )
    return _api_embedding_provider


@router.post("/search", response_model=SearchResponse)
async def search(
    body: SearchRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
    auth: Annotated[tuple[Namespace, ApiKey], Depends(apply_rate_limit)],
) -> SearchResponse:
    """Search documents within the authenticated namespace."""
    namespace, _ = auth
    provider = _get_embedding_provider()
    svc = SearchService(session, namespace.id, provider)
    return await svc.search(body)
