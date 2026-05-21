"""Celery worker signals — preload the embedding model once at startup.

Loading a sentence-transformer model takes ~2–3 seconds. By doing it at
``worker_init`` time, every subsequent task gets instant access to the
model without paying the load cost per task.
"""

from __future__ import annotations

from celery.signals import worker_init

from dokubase.core.config import get_settings
from dokubase.core.logging import configure_logging

_embedding_provider = None


@worker_init.connect
def on_worker_init(**_kwargs) -> None:
    """Called once when the Celery worker process starts."""
    configure_logging()

    global _embedding_provider
    from dokubase.services.embedding import SentenceTransformerProvider

    settings = get_settings()
    _embedding_provider = SentenceTransformerProvider(settings.embedding_model_name)


def get_embedding_provider():
    """Retrieve the pre-loaded embedding provider.

    Must only be called inside a Celery task (after worker_init).
    """
    if _embedding_provider is None:
        raise RuntimeError("Embedding provider not initialized — worker_init not called")
    return _embedding_provider
