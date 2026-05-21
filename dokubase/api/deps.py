"""FastAPI dependency injection — session, auth, rate limiting.

Dependencies form a chain:
  get_session → get_current_namespace → (service constructors in routes)

Admin endpoints use ``require_admin`` instead of namespace auth.
Rate limiting is applied per API key via a Redis sliding window.
"""

from __future__ import annotations

import time
from typing import Annotated

import structlog
from fastapi import Depends, Header, Request
from sqlalchemy.ext.asyncio import AsyncSession

from dokubase.core.config import Settings, get_settings
from dokubase.core.db import build_async_session_factory
from dokubase.core.exceptions import AuthenticationError, RateLimitExceeded
from dokubase.core.redis import get_redis_pool
from dokubase.core.security import hash_api_key
from dokubase.models.namespace import ApiKey, Namespace
from dokubase.repositories.namespace import ApiKeyRepository

logger = structlog.get_logger()

# Module-level session factory — created once, reused across requests
_session_factory = None


def _get_session_factory():
    global _session_factory
    if _session_factory is None:
        _session_factory = build_async_session_factory(get_settings())
    return _session_factory


async def get_session():
    """Yield an async database session per request, with auto-commit/rollback."""
    factory = _get_session_factory()
    async with factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def get_current_namespace(
    session: Annotated[AsyncSession, Depends(get_session)],
    x_api_key: Annotated[str, Header(alias="X-API-Key")],
) -> tuple[Namespace, ApiKey]:
    """Authenticate the request via API key and return (namespace, api_key).

    The API key is looked up by hash (indexed column), then verified
    with timing-safe comparison. The namespace is loaded via the FK
    relationship.
    """
    key_repo = ApiKeyRepository(session)
    api_key = await key_repo.get_by_raw_key(x_api_key)
    if api_key is None:
        raise AuthenticationError("Invalid or inactive API key")

    # Eagerly load the namespace
    namespace = await session.get(Namespace, api_key.namespace_id)
    if namespace is None:
        raise AuthenticationError("Namespace not found for this API key")

    # Fire-and-forget: update last_used_at
    await key_repo.touch_last_used(api_key.id)

    return namespace, api_key


async def require_admin(
    settings: Annotated[Settings, Depends(get_settings)],
    x_api_key: Annotated[str, Header(alias="X-API-Key")],
) -> None:
    """Verify the request carries the admin API key (env var).

    Admin endpoints (create/delete namespace) are not tied to any
    namespace — they use a global secret instead.
    """
    if x_api_key != settings.admin_api_key:
        raise AuthenticationError("Invalid admin API key")


async def apply_rate_limit(
    request: Request,
    auth: Annotated[tuple[Namespace, ApiKey], Depends(get_current_namespace)],
) -> tuple[Namespace, ApiKey]:
    """Sliding window rate limiter using Redis sorted sets.

    Each API key gets a sorted set keyed by ``rl:{key_hash_prefix}``.
    Members are timestamps (score = timestamp). On each request:
    1. Remove entries older than 60 seconds
    2. Count remaining entries
    3. If count >= rate_limit_rpm, reject with 429
    4. Otherwise, add current timestamp

    This runs AFTER ``get_current_namespace`` so we have the key's RPM.
    """
    namespace, api_key = auth
    redis = get_redis_pool()
    window_key = f"rl:{api_key.key_prefix}"
    now = time.time()
    window_start = now - 60.0

    pipe = redis.pipeline(transaction=True)
    pipe.zremrangebyscore(window_key, "-inf", window_start)
    pipe.zcard(window_key)
    pipe.zadd(window_key, {str(now): now})
    pipe.expire(window_key, 120)  # TTL slightly longer than window
    results = await pipe.execute()

    current_count = results[1]
    if current_count >= api_key.rate_limit_rpm:
        logger.warning(
            "rate_limit_exceeded",
            key_prefix=api_key.key_prefix,
            rpm=api_key.rate_limit_rpm,
        )
        raise RateLimitExceeded(
            f"Rate limit exceeded: {api_key.rate_limit_rpm} requests per minute"
        )

    return namespace, api_key
