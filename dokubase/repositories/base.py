"""Generic async repository — DRY CRUD for any SQLAlchemy model.

Every concrete repository inherits from ``GenericRepository[T]`` and gets
``get_by_id``, ``list_all``, ``create``, ``update``, ``delete`` for free.

Namespace-scoped repositories inherit ``NamespaceScopedRepository`` which
automatically adds a ``WHERE namespace_id = ?`` filter to every query,
enforcing multi-tenant isolation at the repository layer.
"""

from __future__ import annotations

from typing import Any, Generic, Sequence, TypeVar

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from dokubase.models.base import Base

T = TypeVar("T", bound=Base)


class GenericRepository(Generic[T]):
    """Base async repository for single-table CRUD.

    Subclasses set ``model`` to the ORM class.
    """

    model: type[T]

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(self, entity_id: int) -> T | None:
        return await self.session.get(self.model, entity_id)

    async def list_all(
        self, *, offset: int = 0, limit: int = 20
    ) -> tuple[Sequence[T], int]:
        """Return ``(items, total_count)``."""
        count_q = select(func.count()).select_from(self.model)
        total = (await self.session.execute(count_q)).scalar_one()

        items_q = (
            select(self.model)
            .order_by(self.model.id)  # type: ignore[attr-defined]
            .offset(offset)
            .limit(limit)
        )
        items = (await self.session.execute(items_q)).scalars().all()
        return items, total

    async def create(self, entity: T) -> T:
        self.session.add(entity)
        await self.session.flush()
        await self.session.refresh(entity)
        return entity

    async def update(self, entity: T, data: dict[str, Any]) -> T:
        for key, value in data.items():
            setattr(entity, key, value)
        await self.session.flush()
        await self.session.refresh(entity)
        return entity

    async def delete(self, entity: T) -> None:
        await self.session.delete(entity)
        await self.session.flush()


class NamespaceScopedRepository(GenericRepository[T]):
    """Repository that always filters by ``namespace_id``.

    Every query is automatically scoped so tenant A cannot see tenant B's
    data — the filter is injected here, not in service or route code.
    """

    def __init__(self, session: AsyncSession, namespace_id: int) -> None:
        super().__init__(session)
        self.namespace_id = namespace_id

    async def get_by_id(self, entity_id: int) -> T | None:
        stmt = select(self.model).where(
            self.model.id == entity_id,  # type: ignore[attr-defined]
            self.model.namespace_id == self.namespace_id,  # type: ignore[attr-defined]
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_all(
        self, *, offset: int = 0, limit: int = 20
    ) -> tuple[Sequence[T], int]:
        base = select(self.model).where(
            self.model.namespace_id == self.namespace_id  # type: ignore[attr-defined]
        )
        count_q = select(func.count()).select_from(base.subquery())
        total = (await self.session.execute(count_q)).scalar_one()

        items_q = (
            base.order_by(self.model.id)  # type: ignore[attr-defined]
            .offset(offset)
            .limit(limit)
        )
        items = (await self.session.execute(items_q)).scalars().all()
        return items, total
