"""Namespace and API key repositories.

Namespace lookup is always by slug (public-facing identifier).
API key lookup hashes the candidate and scans all active keys.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select, update

from dokubase.core.security import hash_api_key, verify_api_key
from dokubase.models.namespace import ApiKey, Namespace
from dokubase.repositories.base import GenericRepository


class NamespaceRepository(GenericRepository[Namespace]):
    model = Namespace

    async def get_by_slug(self, slug: str) -> Namespace | None:
        stmt = select(Namespace).where(Namespace.slug == slug)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def slug_exists(self, slug: str) -> bool:
        stmt = select(Namespace.id).where(Namespace.slug == slug)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none() is not None


class ApiKeyRepository(GenericRepository[ApiKey]):
    model = ApiKey

    async def get_by_raw_key(self, raw_key: str) -> ApiKey | None:
        """Look up an API key by its raw value.

        Computes SHA-256 hash, then does a direct index lookup on key_hash.
        Timing-safe comparison via ``verify_api_key`` guards against
        hash collisions (astronomically unlikely but defense in depth).
        """
        candidate_hash = hash_api_key(raw_key)
        stmt = select(ApiKey).where(
            ApiKey.key_hash == candidate_hash,
            ApiKey.is_active.is_(True),
        )
        result = await self.session.execute(stmt)
        key = result.scalar_one_or_none()
        if key is None:
            return None
        # Belt-and-suspenders: constant-time comparison
        if not verify_api_key(raw_key, key.key_hash):
            return None
        return key

    async def touch_last_used(self, key_id: int) -> None:
        """Update last_used_at timestamp (fire-and-forget)."""
        stmt = (
            update(ApiKey)
            .where(ApiKey.id == key_id)
            .values(last_used_at=datetime.now(timezone.utc))
        )
        await self.session.execute(stmt)

    async def list_for_namespace(self, namespace_id: int) -> list[ApiKey]:
        stmt = (
            select(ApiKey)
            .where(ApiKey.namespace_id == namespace_id)
            .order_by(ApiKey.created_at)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def deactivate(self, key_id: int) -> None:
        stmt = update(ApiKey).where(ApiKey.id == key_id).values(is_active=False)
        await self.session.execute(stmt)
