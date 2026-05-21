"""Namespace and API key management routes.

Admin-only:
  POST   /namespaces          — create namespace (returns raw API key once)
  DELETE /namespaces/{slug}   — delete namespace and all its data

Namespace-scoped (requires X-API-Key for that namespace):
  GET    /namespaces/{slug}           — get namespace info
  POST   /namespaces/{slug}/keys      — issue new API key
  GET    /namespaces/{slug}/keys      — list API keys (prefix only)
  DELETE /namespaces/{slug}/keys/{prefix} — revoke an API key
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from dokubase.api.deps import apply_rate_limit, get_session, require_admin
from dokubase.models.namespace import ApiKey, Namespace
from dokubase.schemas.common import PaginatedResponse
from dokubase.schemas.namespace import (
    ApiKeyCreate,
    ApiKeyCreatedResponse,
    ApiKeyRead,
    NamespaceCreate,
    NamespaceCreatedResponse,
    NamespaceRead,
)
from dokubase.services.namespace import NamespaceService

router = APIRouter(prefix="/namespaces", tags=["namespaces"])


# ── Admin endpoints ──────────────────────────────────────────────────


@router.post("", status_code=201, response_model=NamespaceCreatedResponse)
async def create_namespace(
    data: NamespaceCreate,
    session: Annotated[AsyncSession, Depends(get_session)],
    _admin: Annotated[None, Depends(require_admin)],
) -> NamespaceCreatedResponse:
    svc = NamespaceService(session)
    return await svc.create_namespace(data)


@router.delete("/{slug}", status_code=204)
async def delete_namespace(
    slug: str,
    session: Annotated[AsyncSession, Depends(get_session)],
    _admin: Annotated[None, Depends(require_admin)],
) -> None:
    svc = NamespaceService(session)
    await svc.delete_namespace(slug)


@router.get("", response_model=PaginatedResponse[NamespaceRead])
async def list_namespaces(
    session: Annotated[AsyncSession, Depends(get_session)],
    _admin: Annotated[None, Depends(require_admin)],
    offset: int = 0,
    limit: int = 20,
) -> PaginatedResponse[NamespaceRead]:
    svc = NamespaceService(session)
    items, total = await svc.list_namespaces(offset=offset, limit=limit)
    return PaginatedResponse(items=items, total=total, offset=offset, limit=limit)


# ── Namespace-scoped endpoints ───────────────────────────────────────


@router.get("/{slug}", response_model=NamespaceRead)
async def get_namespace(
    slug: str,
    session: Annotated[AsyncSession, Depends(get_session)],
    auth: Annotated[tuple[Namespace, ApiKey], Depends(apply_rate_limit)],
) -> NamespaceRead:
    svc = NamespaceService(session)
    return await svc.get_namespace(slug)


# ── API Key management ───────────────────────────────────────────────


@router.post("/{slug}/keys", status_code=201, response_model=ApiKeyCreatedResponse)
async def create_api_key(
    slug: str,
    data: ApiKeyCreate,
    session: Annotated[AsyncSession, Depends(get_session)],
    _admin: Annotated[None, Depends(require_admin)],
) -> ApiKeyCreatedResponse:
    svc = NamespaceService(session)
    return await svc.create_api_key(slug, data)


@router.get("/{slug}/keys", response_model=list[ApiKeyRead])
async def list_api_keys(
    slug: str,
    session: Annotated[AsyncSession, Depends(get_session)],
    _admin: Annotated[None, Depends(require_admin)],
) -> list[ApiKeyRead]:
    svc = NamespaceService(session)
    return await svc.list_api_keys(slug)


@router.delete("/{slug}/keys/{prefix}", status_code=204)
async def revoke_api_key(
    slug: str,
    prefix: str,
    session: Annotated[AsyncSession, Depends(get_session)],
    _admin: Annotated[None, Depends(require_admin)],
) -> None:
    svc = NamespaceService(session)
    await svc.revoke_api_key(slug, prefix)
