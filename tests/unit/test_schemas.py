"""Unit tests for Pydantic schemas — validation rules and serialization."""

import uuid
from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from dokubase.schemas.namespace import ApiKeyCreate, NamespaceCreate
from dokubase.schemas.search import SearchMode, SearchRequest


class TestNamespaceCreate:
    def test_valid_slug(self):
        ns = NamespaceCreate(slug="my-company", display_name="My Company")
        assert ns.slug == "my-company"

    def test_slug_min_length(self):
        with pytest.raises(ValidationError):
            NamespaceCreate(slug="a", display_name="Too Short")

    def test_slug_rejects_uppercase(self):
        with pytest.raises(ValidationError):
            NamespaceCreate(slug="MyCompany", display_name="Bad")

    def test_slug_rejects_special_chars(self):
        with pytest.raises(ValidationError):
            NamespaceCreate(slug="my_company", display_name="Underscore")

    def test_slug_rejects_leading_hyphen(self):
        with pytest.raises(ValidationError):
            NamespaceCreate(slug="-leading", display_name="Bad")

    def test_slug_rejects_trailing_hyphen(self):
        with pytest.raises(ValidationError):
            NamespaceCreate(slug="trailing-", display_name="Bad")

    def test_slug_allows_numbers(self):
        ns = NamespaceCreate(slug="team42", display_name="Team 42")
        assert ns.slug == "team42"

    def test_display_name_required(self):
        with pytest.raises(ValidationError):
            NamespaceCreate(slug="valid", display_name="")


class TestApiKeyCreate:
    def test_defaults(self):
        key = ApiKeyCreate()
        assert key.label is None
        assert key.rate_limit_rpm == 60

    def test_custom_rpm(self):
        key = ApiKeyCreate(label="prod", rate_limit_rpm=1000)
        assert key.rate_limit_rpm == 1000

    def test_rpm_min(self):
        with pytest.raises(ValidationError):
            ApiKeyCreate(rate_limit_rpm=0)

    def test_rpm_max(self):
        with pytest.raises(ValidationError):
            ApiKeyCreate(rate_limit_rpm=99999)


class TestSearchRequest:
    def test_defaults(self):
        req = SearchRequest(query="how to reset password")
        assert req.mode == SearchMode.HYBRID
        assert req.top_k == 10
        assert req.min_score == 0.0
        assert req.document_ids is None

    def test_empty_query_rejected(self):
        with pytest.raises(ValidationError):
            SearchRequest(query="")

    def test_top_k_bounds(self):
        with pytest.raises(ValidationError):
            SearchRequest(query="test", top_k=0)
        with pytest.raises(ValidationError):
            SearchRequest(query="test", top_k=200)

    def test_vector_mode(self):
        req = SearchRequest(query="test", mode=SearchMode.VECTOR)
        assert req.mode == SearchMode.VECTOR

    def test_document_filter(self):
        uid = uuid.uuid4()
        req = SearchRequest(query="test", document_ids=[uid])
        assert req.document_ids == [uid]

    def test_min_score_bounds(self):
        with pytest.raises(ValidationError):
            SearchRequest(query="test", min_score=-0.1)
        with pytest.raises(ValidationError):
            SearchRequest(query="test", min_score=1.5)
