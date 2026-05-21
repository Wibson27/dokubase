"""Webhook endpoint and delivery repositories."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Sequence

from sqlalchemy import select, update

from dokubase.models.webhook import WebhookDelivery, WebhookEndpoint
from dokubase.repositories.base import NamespaceScopedRepository


class WebhookEndpointRepository(NamespaceScopedRepository[WebhookEndpoint]):
    model = WebhookEndpoint

    async def list_active_for_event(self, event_type: str) -> Sequence[WebhookEndpoint]:
        """Return all active endpoints that subscribe to ``event_type``."""
        stmt = (
            select(WebhookEndpoint)
            .where(
                WebhookEndpoint.namespace_id == self.namespace_id,
                WebhookEndpoint.is_active.is_(True),
                WebhookEndpoint.events.any(event_type),
            )
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()


class WebhookDeliveryRepository:
    """Delivery tracking — not namespace-scoped (keyed by webhook_id)."""

    def __init__(self, session) -> None:
        self.session = session

    async def create(self, delivery: WebhookDelivery) -> WebhookDelivery:
        self.session.add(delivery)
        await self.session.flush()
        await self.session.refresh(delivery)
        return delivery

    async def get_pending_retries(self, limit: int = 50) -> Sequence[WebhookDelivery]:
        """Fetch deliveries that are due for retry."""
        now = datetime.now(timezone.utc)
        stmt = (
            select(WebhookDelivery)
            .where(
                WebhookDelivery.status == "pending",
                WebhookDelivery.next_retry_at <= now,
                WebhookDelivery.attempts < WebhookDelivery.max_attempts,
            )
            .order_by(WebhookDelivery.next_retry_at)
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def mark_delivered(self, delivery_id: int) -> None:
        stmt = (
            update(WebhookDelivery)
            .where(WebhookDelivery.id == delivery_id)
            .values(
                status="delivered",
                delivered_at=datetime.now(timezone.utc),
            )
        )
        await self.session.execute(stmt)

    async def mark_failed(
        self, delivery_id: int, error: str, next_retry: datetime | None
    ) -> None:
        values: dict = {
            "last_error": error,
            "attempts": WebhookDelivery.attempts + 1,
        }
        if next_retry is None:
            values["status"] = "failed"
        else:
            values["next_retry_at"] = next_retry
        stmt = (
            update(WebhookDelivery)
            .where(WebhookDelivery.id == delivery_id)
            .values(**values)
        )
        await self.session.execute(stmt)

    async def list_by_endpoint(
        self, webhook_id: int, *, offset: int = 0, limit: int = 20
    ) -> Sequence[WebhookDelivery]:
        stmt = (
            select(WebhookDelivery)
            .where(WebhookDelivery.webhook_id == webhook_id)
            .order_by(WebhookDelivery.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()
