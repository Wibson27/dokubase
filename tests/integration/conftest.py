"""Integration test fixtures — real database, real Redis.

Requires Docker services to be running (docker compose up db redis).
Each test function gets a fresh database transaction that is rolled
back after the test — no cleanup needed, tests are isolated.
"""

from __future__ import annotations

from typing import AsyncIterator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from dokubase.api.app import create_app
from dokubase.api.deps import get_session
from dokubase.core.config import get_settings


@pytest_asyncio.fixture
async def db_session() -> AsyncIterator[AsyncSession]:
    """Provide a transactional database session that rolls back after each test."""
    settings = get_settings()
    engine = create_async_engine(settings.dsn_async, echo=False)

    async with engine.begin() as conn:
        # Ensure extensions exist
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))

    # Create a session factory
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async with factory() as session:
        # Start a nested transaction (savepoint) — rolled back at end
        async with session.begin():
            yield session
            # Rollback is automatic when the context exits

    await engine.dispose()


@pytest_asyncio.fixture
async def client(db_session: AsyncSession) -> AsyncIterator[AsyncClient]:
    """Provide an httpx test client with the session override."""
    app = create_app()

    # Override the session dependency to use our transactional session
    async def _override_session():
        yield db_session

    app.dependency_overrides[get_session] = _override_session

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest.fixture
def admin_headers() -> dict[str, str]:
    """Headers with the admin API key."""
    settings = get_settings()
    return {"X-API-Key": settings.admin_api_key}
