"""Domain exception hierarchy.

Each exception carries a ``status_code`` so the FastAPI error handler
can translate it into the correct HTTP response without a mapping table.
"""

from __future__ import annotations


class DokubaseError(Exception):
    """Base for all domain exceptions."""

    status_code: int = 500


class NotFoundError(DokubaseError):
    status_code = 404


class ConflictError(DokubaseError):
    """Duplicate document (same checksum within a namespace)."""

    status_code = 409


class UnsupportedDocumentType(DokubaseError):
    status_code = 422


class RateLimitExceeded(DokubaseError):
    status_code = 429


class AuthenticationError(DokubaseError):
    status_code = 401
