"""Root conftest — shared fixtures for all tests.

Unit tests use mocks and don't touch infrastructure.
Integration tests require Docker services (postgres, redis).
"""

from __future__ import annotations

import os

import pytest


@pytest.fixture(scope="session", autouse=True)
def _set_test_env():
    """Ensure test environment variables are set before anything imports config."""
    defaults = {
        "DOKUBASE_DB_HOST": "localhost",
        "DOKUBASE_DB_PORT": "5433",
        "DOKUBASE_DB_NAME": "dokubase_test",
        "DOKUBASE_DB_USER": "dokubase",
        "DOKUBASE_DB_PASSWORD": "dokubase",
        "DOKUBASE_REDIS_URL": "redis://localhost:6380/0",
        "DOKUBASE_CELERY_BROKER_URL": "redis://localhost:6380/1",
        "DOKUBASE_CELERY_RESULT_BACKEND": "redis://localhost:6380/2",
        "DOKUBASE_ADMIN_API_KEY": "dk_admin_test_key_for_testing",
    }
    for key, value in defaults.items():
        os.environ.setdefault(key, value)
