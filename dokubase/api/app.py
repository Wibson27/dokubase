"""FastAPI application factory.

Lifespan:
  - startup: initialize Redis pool, configure logging
  - shutdown: close Redis pool

Exception handlers translate domain exceptions into JSON responses
with the correct HTTP status code.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

import structlog
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import ORJSONResponse

from dokubase.core.config import get_settings
from dokubase.core.exceptions import DokubaseError
from dokubase.core.logging import configure_logging
from dokubase.core.redis import close_redis, init_redis
from dokubase.schemas.common import ErrorResponse

logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Startup/shutdown lifecycle hooks."""
    configure_logging()
    settings = get_settings()

    logger.info("api_startup", host=settings.api_host, port=settings.api_port)
    await init_redis(settings)

    yield

    await close_redis()
    logger.info("api_shutdown")


def create_app() -> FastAPI:
    """Build the FastAPI application with all middleware and routes."""
    settings = get_settings()

    app = FastAPI(
        title="Dokubase",
        summary="Self-hostable semantic knowledge base search API",
        version="0.1.0",
        lifespan=lifespan,
        default_response_class=ORJSONResponse,
        docs_url="/docs",
        redoc_url="/redoc",
    )

    # ── Middleware (order matters: last added = first executed) ──────
    origins = [o.strip() for o in settings.cors_origins.split(",")]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    from dokubase.api.middleware.logging import RequestLoggingMiddleware

    app.add_middleware(RequestLoggingMiddleware)

    # ── Exception handlers ───────────────────────────────────────────

    @app.exception_handler(DokubaseError)
    async def domain_error_handler(_req: Request, exc: DokubaseError) -> ORJSONResponse:
        body = ErrorResponse(error=exc.__class__.__name__, detail=str(exc))
        return ORJSONResponse(
            status_code=exc.status_code,
            content=body.model_dump(),
        )

    # ── Routes ───────────────────────────────────────────────────────
    from dokubase.api.routes.documents import router as documents_router
    from dokubase.api.routes.health import router as health_router
    from dokubase.api.routes.namespaces import router as namespaces_router
    from dokubase.api.routes.search import router as search_router
    from dokubase.api.routes.webhooks import router as webhooks_router

    app.include_router(health_router)
    app.include_router(namespaces_router)
    app.include_router(documents_router)
    app.include_router(search_router)
    app.include_router(webhooks_router)

    return app


app = create_app()
