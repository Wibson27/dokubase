"""Webhook service — endpoint management and delivery dispatch.

When a document is processed (success or failure), this service finds
all active endpoints subscribed to that event and creates delivery
records, then dispatches Celery tasks for the actual HTTP delivery.
"""

from __future__ import annotations

import secrets
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from dokubase.core.exceptions import NotFoundError
from dokubase.models.webhook import WebhookDelivery, WebhookEndpoint
from dokubase.repositories.webhook import (
    WebhookDeliveryRepository,
    WebhookEndpointRepository,
)
from dokubase.schemas.webhook import (
    WebhookDeliveryRead,
    WebhookEndpointCreate,
    WebhookEndpointCreatedResponse,
    WebhookEndpointRead,
    WebhookEndpointUpdate,
)


class WebhookService:
    def __init__(self, session: AsyncSession, namespace_id: int) -> None:
        self._session = session
        self._namespace_id = namespace_id
        self._endpoint_repo = WebhookEndpointRepository(session, namespace_id)
        self._delivery_repo = WebhookDeliveryRepository(session)

    # ── Endpoint CRUD ────────────────────────────────────────────────

    async def create_endpoint(
        self, data: WebhookEndpointCreate
    ) -> WebhookEndpointCreatedResponse:
        secret = secrets.token_urlsafe(32)
        endpoint = WebhookEndpoint(
            namespace_id=self._namespace_id,
            url=str(data.url),
            secret=secret,
            events=data.events,
        )
        endpoint = await self._endpoint_repo.create(endpoint)
        return WebhookEndpointCreatedResponse(
            endpoint=WebhookEndpointRead.model_validate(endpoint),
            secret=secret,
        )

    async def list_endpoints(self) -> list[WebhookEndpointRead]:
        items, _ = await self._endpoint_repo.list_all(offset=0, limit=100)
        return [WebhookEndpointRead.model_validate(ep) for ep in items]

    async def update_endpoint(
        self, endpoint_id: int, data: WebhookEndpointUpdate
    ) -> WebhookEndpointRead:
        endpoint = await self._endpoint_repo.get_by_id(endpoint_id)
        if endpoint is None:
            raise NotFoundError(f"Webhook endpoint {endpoint_id} not found")

        update_data = data.model_dump(exclude_unset=True)
        if "url" in update_data and update_data["url"] is not None:
            update_data["url"] = str(update_data["url"])

        endpoint = await self._endpoint_repo.update(endpoint, update_data)
        return WebhookEndpointRead.model_validate(endpoint)

    async def delete_endpoint(self, endpoint_id: int) -> None:
        endpoint = await self._endpoint_repo.get_by_id(endpoint_id)
        if endpoint is None:
            raise NotFoundError(f"Webhook endpoint {endpoint_id} not found")
        await self._endpoint_repo.delete(endpoint)

    # ── Delivery dispatch ────────────────────────────────────────────

    async def dispatch_event(self, event_type: str, payload: dict) -> int:
        """Create delivery records for all endpoints subscribed to this event.

        Returns the number of deliveries created.
        """
        endpoints = await self._endpoint_repo.list_active_for_event(event_type)
        count = 0
        for ep in endpoints:
            delivery = WebhookDelivery(
                webhook_id=ep.id,
                event_type=event_type,
                payload=payload,
                status="pending",
                next_retry_at=datetime.now(timezone.utc),
            )
            await self._delivery_repo.create(delivery)
            count += 1

        # Dispatch Celery task to process pending deliveries
        if count > 0:
            from dokubase.worker.tasks.deliver_webhook import deliver_webhooks_task

            deliver_webhooks_task.delay()

        return count

    # ── Delivery observability ───────────────────────────────────────

    async def list_deliveries(
        self, endpoint_id: int, *, offset: int = 0, limit: int = 20
    ) -> list[WebhookDeliveryRead]:
        endpoint = await self._endpoint_repo.get_by_id(endpoint_id)
        if endpoint is None:
            raise NotFoundError(f"Webhook endpoint {endpoint_id} not found")
        deliveries = await self._delivery_repo.list_by_endpoint(
            endpoint_id, offset=offset, limit=limit
        )
        return [WebhookDeliveryRead.model_validate(d) for d in deliveries]
