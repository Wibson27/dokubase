"""Single source of truth for all dokubase configuration.

Every setting is read from environment variables (or .env file).
Prefixed with DOKUBASE_ to avoid collisions with other services.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # ── Database ──────────────────────────────────
    db_host: str = Field(alias="DOKUBASE_DB_HOST")
    db_port: int = Field(default=5432, alias="DOKUBASE_DB_PORT")
    db_name: str = Field(default="dokubase", alias="DOKUBASE_DB_NAME")
    db_user: str = Field(alias="DOKUBASE_DB_USER")
    db_password: str = Field(alias="DOKUBASE_DB_PASSWORD")
    db_pool_size: int = Field(default=20, alias="DOKUBASE_DB_POOL_SIZE")
    db_max_overflow: int = Field(default=10, alias="DOKUBASE_DB_MAX_OVERFLOW")

    # ── Redis ─────────────────────────────────────
    redis_url: str = Field(default="redis://redis:6379/0", alias="DOKUBASE_REDIS_URL")

    # ── Celery ────────────────────────────────────
    celery_broker_url: str = Field(
        default="redis://redis:6379/1", alias="DOKUBASE_CELERY_BROKER_URL"
    )
    celery_result_backend: str = Field(
        default="redis://redis:6379/2", alias="DOKUBASE_CELERY_RESULT_BACKEND"
    )
    celery_concurrency: int = Field(default=2, alias="DOKUBASE_CELERY_CONCURRENCY")

    # ── Embedding ─────────────────────────────────
    embedding_model_name: str = Field(
        default="sentence-transformers/all-MiniLM-L6-v2",
        alias="DOKUBASE_EMBEDDING_MODEL",
    )
    embedding_dimension: int = Field(default=384, alias="DOKUBASE_EMBEDDING_DIMENSION")
    embedding_batch_size: int = Field(default=64, alias="DOKUBASE_EMBEDDING_BATCH_SIZE")

    # ── Chunking ──────────────────────────────────
    chunk_size: int = Field(default=512, alias="DOKUBASE_CHUNK_SIZE")
    chunk_overlap: int = Field(default=64, alias="DOKUBASE_CHUNK_OVERLAP")

    # ── Search ────────────────────────────────────
    search_default_top_k: int = Field(default=10, alias="DOKUBASE_SEARCH_TOP_K")
    search_rrf_k: int = Field(default=60, alias="DOKUBASE_SEARCH_RRF_K")

    # ── Rate limiting ─────────────────────────────
    rate_limit_default_rpm: int = Field(default=60, alias="DOKUBASE_RATE_LIMIT_RPM")

    # ── Webhook ───────────────────────────────────
    webhook_timeout_seconds: int = Field(default=10, alias="DOKUBASE_WEBHOOK_TIMEOUT")
    webhook_max_retries: int = Field(default=5, alias="DOKUBASE_WEBHOOK_MAX_RETRIES")

    # ── API ───────────────────────────────────────
    api_host: str = Field(default="0.0.0.0", alias="DOKUBASE_API_HOST")
    api_port: int = Field(default=8000, alias="DOKUBASE_API_PORT")
    cors_origins: str = Field(default="*", alias="DOKUBASE_CORS_ORIGINS")
    admin_api_key: str = Field(alias="DOKUBASE_ADMIN_API_KEY")

    # ── Upload ────────────────────────────────────
    max_upload_size_mb: int = Field(default=50, alias="DOKUBASE_MAX_UPLOAD_MB")

    @property
    def dsn_async(self) -> str:
        return (
            f"postgresql+asyncpg://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
        )

    @property
    def dsn_sync(self) -> str:
        return (
            f"postgresql+psycopg://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
