"""Unit tests for the exception hierarchy — verifies status codes."""

from dokubase.core.exceptions import (
    AuthenticationError,
    ConflictError,
    DokubaseError,
    NotFoundError,
    RateLimitExceeded,
    UnsupportedDocumentType,
)


class TestExceptionStatusCodes:
    def test_base_error(self):
        assert DokubaseError.status_code == 500

    def test_not_found(self):
        assert NotFoundError.status_code == 404

    def test_conflict(self):
        assert ConflictError.status_code == 409

    def test_unsupported_type(self):
        assert UnsupportedDocumentType.status_code == 422

    def test_rate_limit(self):
        assert RateLimitExceeded.status_code == 429

    def test_auth_error(self):
        assert AuthenticationError.status_code == 401

    def test_inheritance(self):
        assert issubclass(NotFoundError, DokubaseError)
        assert issubclass(ConflictError, DokubaseError)
        assert issubclass(RateLimitExceeded, DokubaseError)

    def test_message(self):
        exc = NotFoundError("Document not found")
        assert str(exc) == "Document not found"
