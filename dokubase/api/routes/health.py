"""Health check endpoint — no auth required.

Returns service status, database connectivity, and Redis connectivity.
Used by Docker health checks and load balancers.
"""

from __future__ import annotations

import structlog
from fastapi import APIRouter
from sqlalchemy import text

from dokubase.core.config import get_settings
from dokubase.core.db import build_async_session_factory
from dokubase.core.redis import get_redis_pool

logger = structlog.get_logger()
router = APIRouter(tags=["health"])


@router.get("/health")
async def health_check() -> dict:
    """Liveness + readiness probe."""
    status = {"status": "ok", "database": "unknown", "redis": "unknown"}

    # Database check
    try:
        factory = build_async_session_factory(get_settings())
        async with factory() as session:
            await session.execute(text("SELECT 1"))
        status["database"] = "ok"
    except Exception as exc:
        status["database"] = f"error: {exc}"
        status["status"] = "degraded"

    # Redis check
    try:
        redis = get_redis_pool()
        await redis.ping()
        status["redis"] = "ok"
    except Exception as exc:
        status["redis"] = f"error: {exc}"
        status["status"] = "degraded"

    return status
