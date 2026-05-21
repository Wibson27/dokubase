"""Webhook endpoint and delivery tracking schemas."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, HttpUrl

from dokubase.schemas.common import OrmBase


# ── Endpoint ─────────────────────────────────────────────────────────


class WebhookEndpointCreate(BaseModel):
    """POST /webhooks — register a new webhook endpoint."""

    url: HttpUrl
    events: list[str] = Field(
        default=["document.completed", "document.failed"],
        description="Event types to subscribe to.",
    )


class WebhookEndpointRead(OrmBase):
    """Public webhook endpoint info (secret never exposed after creation)."""

    id: int
    url: str
    events: list[str]
    is_active: bool
    created_at: datetime


class WebhookEndpointCreatedResponse(BaseModel):
    """Returned once — includes the HMAC signing secret."""

    endpoint: WebhookEndpointRead
    secret: str = Field(
        ..., description="HMAC-SHA256 signing secret — shown once."
    )


class WebhookEndpointUpdate(BaseModel):
    """PATCH /webhooks/{id} — update subscription."""

    url: HttpUrl | None = None
    events: list[str] | None = None
    is_active: bool | None = None


# ── Delivery ─────────────────────────────────────────────────────────


class WebhookDeliveryRead(OrmBase):
    """Delivery attempt log — visible for observability."""

    id: int
    event_type: str
    status: str
    attempts: int
    max_attempts: int
    last_error: str | None
    next_retry_at: datetime | None
    created_at: datetime
    delivered_at: datetime | None
