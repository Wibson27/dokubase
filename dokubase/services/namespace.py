"""Namespace service — orchestrates namespace and API key lifecycle.

The service layer owns business rules (slug uniqueness, key generation).
The repository layer owns SQL. This separation means business logic
can be tested without a database by mocking the repository.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from dokubase.core.exceptions import ConflictError, NotFoundError
from dokubase.core.security import extract_prefix, generate_api_key, hash_api_key
from dokubase.models.namespace import ApiKey, Namespace
from dokubase.repositories.namespace import ApiKeyRepository, NamespaceRepository
from dokubase.schemas.namespace import (
    ApiKeyCreate,
    ApiKeyCreatedResponse,
    ApiKeyRead,
    NamespaceCreate,
    NamespaceCreatedResponse,
    NamespaceRead,
)


class NamespaceService:
    def __init__(self, session: AsyncSession) -> None:
        self._ns_repo = NamespaceRepository(session)
        self._key_repo = ApiKeyRepository(session)

    async def create_namespace(self, data: NamespaceCreate) -> NamespaceCreatedResponse:
        """Create a namespace and its first API key atomically."""
        if await self._ns_repo.slug_exists(data.slug):
            raise ConflictError(f"Namespace slug '{data.slug}' already exists")

        namespace = Namespace(slug=data.slug, display_name=data.display_name)
        namespace = await self._ns_repo.create(namespace)

        raw_key = generate_api_key()
        api_key = ApiKey(
            namespace_id=namespace.id,
            key_hash=hash_api_key(raw_key),
            key_prefix=extract_prefix(raw_key),
            label="default",
            rate_limit_rpm=60,
        )
        await self._key_repo.create(api_key)

        return NamespaceCreatedResponse(
            namespace=NamespaceRead.model_validate(namespace),
            api_key=raw_key,
        )

    async def get_namespace(self, slug: str) -> NamespaceRead:
        ns = await self._ns_repo.get_by_slug(slug)
        if ns is None:
            raise NotFoundError(f"Namespace '{slug}' not found")
        return NamespaceRead.model_validate(ns)

    async def list_namespaces(
        self, *, offset: int = 0, limit: int = 20
    ) -> tuple[list[NamespaceRead], int]:
        items, total = await self._ns_repo.list_all(offset=offset, limit=limit)
        return [NamespaceRead.model_validate(ns) for ns in items], total

    async def delete_namespace(self, slug: str) -> None:
        ns = await self._ns_repo.get_by_slug(slug)
        if ns is None:
            raise NotFoundError(f"Namespace '{slug}' not found")
        await self._ns_repo.delete(ns)

    # ── API Keys ─────────────────────────────────────────────────────

    async def create_api_key(
        self, namespace_slug: str, data: ApiKeyCreate
    ) -> ApiKeyCreatedResponse:
        ns = await self._ns_repo.get_by_slug(namespace_slug)
        if ns is None:
            raise NotFoundError(f"Namespace '{namespace_slug}' not found")

        raw_key = generate_api_key()
        api_key = ApiKey(
            namespace_id=ns.id,
            key_hash=hash_api_key(raw_key),
            key_prefix=extract_prefix(raw_key),
            label=data.label,
            rate_limit_rpm=data.rate_limit_rpm,
        )
        api_key = await self._key_repo.create(api_key)

        return ApiKeyCreatedResponse(
            key=ApiKeyRead.model_validate(api_key),
            raw_key=raw_key,
        )

    async def list_api_keys(self, namespace_slug: str) -> list[ApiKeyRead]:
        ns = await self._ns_repo.get_by_slug(namespace_slug)
        if ns is None:
            raise NotFoundError(f"Namespace '{namespace_slug}' not found")
        keys = await self._key_repo.list_for_namespace(ns.id)
        return [ApiKeyRead.model_validate(k) for k in keys]

    async def revoke_api_key(self, namespace_slug: str, key_prefix: str) -> None:
        ns = await self._ns_repo.get_by_slug(namespace_slug)
        if ns is None:
            raise NotFoundError(f"Namespace '{namespace_slug}' not found")

        keys = await self._key_repo.list_for_namespace(ns.id)
        target = next((k for k in keys if k.key_prefix == key_prefix), None)
        if target is None:
            raise NotFoundError(f"API key with prefix '{key_prefix}' not found")
        await self._key_repo.deactivate(target.id)
