"""Integration tests for namespace and API key endpoints."""

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_create_namespace(client: AsyncClient, admin_headers: dict):
    """POST /namespaces should create a namespace and return an API key."""
    response = await client.post(
        "/namespaces",
        json={"slug": "test-ns", "display_name": "Test Namespace"},
        headers=admin_headers,
    )
    assert response.status_code == 201
    body = response.json()
    assert body["namespace"]["slug"] == "test-ns"
    assert body["api_key"].startswith("dk_ns_")


@pytest.mark.asyncio
async def test_create_namespace_duplicate_slug(client: AsyncClient, admin_headers: dict):
    """Duplicate slug should return 409 Conflict."""
    payload = {"slug": "dup-test", "display_name": "First"}
    await client.post("/namespaces", json=payload, headers=admin_headers)
    response = await client.post(
        "/namespaces",
        json={"slug": "dup-test", "display_name": "Second"},
        headers=admin_headers,
    )
    assert response.status_code == 409


@pytest.mark.asyncio
async def test_create_namespace_invalid_slug(client: AsyncClient, admin_headers: dict):
    """Invalid slug format should return 422."""
    response = await client.post(
        "/namespaces",
        json={"slug": "BAD_SLUG!", "display_name": "Bad"},
        headers=admin_headers,
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_create_namespace_requires_admin(client: AsyncClient):
    """Without admin key, should return 401."""
    response = await client.post(
        "/namespaces",
        json={"slug": "no-auth", "display_name": "No Auth"},
        headers={"X-API-Key": "wrong_key"},
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_get_namespace(client: AsyncClient, admin_headers: dict):
    """GET /namespaces/{slug} with a valid namespace API key."""
    # Create namespace first
    create_resp = await client.post(
        "/namespaces",
        json={"slug": "get-test", "display_name": "Get Test"},
        headers=admin_headers,
    )
    api_key = create_resp.json()["api_key"]

    # Read it back with the namespace key
    response = await client.get(
        "/namespaces/get-test",
        headers={"X-API-Key": api_key},
    )
    assert response.status_code == 200
    assert response.json()["slug"] == "get-test"


@pytest.mark.asyncio
async def test_list_namespaces(client: AsyncClient, admin_headers: dict):
    """GET /namespaces should return paginated list (admin only)."""
    await client.post(
        "/namespaces",
        json={"slug": "list-a", "display_name": "A"},
        headers=admin_headers,
    )
    await client.post(
        "/namespaces",
        json={"slug": "list-b", "display_name": "B"},
        headers=admin_headers,
    )
    response = await client.get("/namespaces", headers=admin_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["total"] >= 2
    assert len(body["items"]) >= 2


@pytest.mark.asyncio
async def test_create_and_list_api_keys(client: AsyncClient, admin_headers: dict):
    """API key lifecycle: create namespace, issue extra key, list keys."""
    create_resp = await client.post(
        "/namespaces",
        json={"slug": "key-test", "display_name": "Key Test"},
        headers=admin_headers,
    )
    assert create_resp.status_code == 201

    # Create a second key
    key_resp = await client.post(
        "/namespaces/key-test/keys",
        json={"label": "ci-runner", "rate_limit_rpm": 120},
        headers=admin_headers,
    )
    assert key_resp.status_code == 201
    assert key_resp.json()["raw_key"].startswith("dk_ns_")

    # List keys
    list_resp = await client.get(
        "/namespaces/key-test/keys",
        headers=admin_headers,
    )
    assert list_resp.status_code == 200
    keys = list_resp.json()
    assert len(keys) == 2  # default + ci-runner
