"""Shared schema primitives used across all API endpoints.

Provides pagination, error response, and base model configuration.
"""

from __future__ import annotations

from datetime import datetime
from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict

T = TypeVar("T")


class OrmBase(BaseModel):
    """Base for all schemas that read from SQLAlchemy models."""

    model_config = ConfigDict(from_attributes=True)


class PaginationParams(BaseModel):
    """Query parameters for paginated list endpoints."""

    offset: int = 0
    limit: int = 20

    @property
    def effective_limit(self) -> int:
        return min(self.limit, 100)


class PaginatedResponse(OrmBase, Generic[T]):
    """Envelope for paginated collections."""

    items: list[T]
    total: int
    offset: int
    limit: int


class ErrorResponse(BaseModel):
    """Standard error body returned by all error handlers."""

    error: str
    detail: str | None = None


class TimestampMixin(BaseModel):
    """Read-side timestamps present on most resources."""

    created_at: datetime
    updated_at: datetime
