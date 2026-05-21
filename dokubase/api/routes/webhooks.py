"""Webhook endpoint management and delivery log routes.

All endpoints are namespace-scoped via the X-API-Key header.
The HMAC signing secret is returned only once on creation.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from dokubase.api.deps import apply_rate_limit, get_session
from dokubase.models.namespace import ApiKey, Namespace
from dokubase.schemas.webhook import (
    WebhookDeliveryRead,
    WebhookEndpointCreate,
    WebhookEndpointCreatedResponse,
    WebhookEndpointRead,
    WebhookEndpointUpdate,
)
from dokubase.services.webhook import WebhookService

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


def _webhook_service(session: AsyncSession, namespace: Namespace) -> WebhookService:
    return WebhookService(session, namespace.id)


@router.post("", status_code=201, response_model=WebhookEndpointCreatedResponse)
async def create_webhook(
    data: WebhookEndpointCreate,
    session: Annotated[AsyncSession, Depends(get_session)],
    auth: Annotated[tuple[Namespace, ApiKey], Depends(apply_rate_limit)],
) -> WebhookEndpointCreatedResponse:
    namespace, _ = auth
    svc = _webhook_service(session, namespace)
    return await svc.create_endpoint(data)


@router.get("", response_model=list[WebhookEndpointRead])
async def list_webhooks(
    session: Annotated[AsyncSession, Depends(get_session)],
    auth: Annotated[tuple[Namespace, ApiKey], Depends(apply_rate_limit)],
) -> list[WebhookEndpointRead]:
    namespace, _ = auth
    svc = _webhook_service(session, namespace)
    return await svc.list_endpoints()


@router.patch("/{endpoint_id}", response_model=WebhookEndpointRead)
async def update_webhook(
    endpoint_id: int,
    data: WebhookEndpointUpdate,
    session: Annotated[AsyncSession, Depends(get_session)],
    auth: Annotated[tuple[Namespace, ApiKey], Depends(apply_rate_limit)],
) -> WebhookEndpointRead:
    namespace, _ = auth
    svc = _webhook_service(session, namespace)
    return await svc.update_endpoint(endpoint_id, data)


@router.delete("/{endpoint_id}", status_code=204)
async def delete_webhook(
    endpoint_id: int,
    session: Annotated[AsyncSession, Depends(get_session)],
    auth: Annotated[tuple[Namespace, ApiKey], Depends(apply_rate_limit)],
) -> None:
    namespace, _ = auth
    svc = _webhook_service(session, namespace)
    await svc.delete_endpoint(endpoint_id)


# ── Delivery logs ────────────────────────────────────────────────────


@router.get("/{endpoint_id}/deliveries", response_model=list[WebhookDeliveryRead])
async def list_deliveries(
    endpoint_id: int,
    session: Annotated[AsyncSession, Depends(get_session)],
    auth: Annotated[tuple[Namespace, ApiKey], Depends(apply_rate_limit)],
    offset: int = 0,
    limit: int = 20,
) -> list[WebhookDeliveryRead]:
    namespace, _ = auth
    svc = _webhook_service(session, namespace)
    return await svc.list_deliveries(endpoint_id, offset=offset, limit=limit)
