"""Namespace and API key request/response schemas.

Namespace creation returns the namespace info plus the raw API key
(shown only once). Subsequent reads never expose the key again.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from dokubase.schemas.common import OrmBase, TimestampMixin


# ── Namespace ────────────────────────────────────────────────────────


class NamespaceCreate(BaseModel):
    """POST /namespaces — create a new tenant namespace."""

    slug: str = Field(
        ...,
        min_length=2,
        max_length=128,
        pattern=r"^[a-z0-9]([a-z0-9\-]*[a-z0-9])?$",
        description="URL-safe identifier. Lowercase alphanumeric + hyphens.",
    )
    display_name: str = Field(..., min_length=1, max_length=256)


class NamespaceRead(OrmBase, TimestampMixin):
    """Public representation of a namespace."""

    public_id: uuid.UUID
    slug: str
    display_name: str


class NamespaceCreatedResponse(BaseModel):
    """Returned once on creation — includes the raw API key."""

    namespace: NamespaceRead
    api_key: str = Field(
        ..., description="Full API key — store it now, it cannot be retrieved later."
    )


# ── API Key ──────────────────────────────────────────────────────────


class ApiKeyCreate(BaseModel):
    """POST /namespaces/{slug}/keys — issue a new API key."""

    label: str | None = Field(None, max_length=128)
    rate_limit_rpm: int = Field(default=60, ge=1, le=10000)


class ApiKeyRead(OrmBase):
    """Public API key info — prefix only, never the full key."""

    key_prefix: str
    label: str | None
    rate_limit_rpm: int
    is_active: bool
    created_at: datetime
    last_used_at: datetime | None


class ApiKeyCreatedResponse(BaseModel):
    """Returned once on key creation — includes the full key."""

    key: ApiKeyRead
    raw_key: str = Field(
        ..., description="Full API key — shown once, never persisted."
    )
