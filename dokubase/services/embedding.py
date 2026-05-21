"""Embedding provider protocol and concrete implementations.

The protocol allows swapping models (local sentence-transformers,
OpenAI API, etc.) without changing any consumer code. Currently
only the local ``SentenceTransformerProvider`` is implemented.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

import structlog

logger = structlog.get_logger()


@runtime_checkable
class EmbeddingProvider(Protocol):
    """Contract for any embedding backend."""

    @property
    def dimension(self) -> int:
        """Number of dimensions in the output vector."""
        ...

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of texts into vectors.

        Returns a list of float vectors, one per input text.
        """
        ...


class SentenceTransformerProvider:
    """Local embedding via HuggingFace sentence-transformers.

    Loaded once at Celery worker startup (see ``worker/signals.py``).
    The model is downloaded at Docker build time, so no network call
    happens at runtime.
    """

    def __init__(self, model_name: str) -> None:
        from sentence_transformers import SentenceTransformer

        logger.info("loading_embedding_model", model=model_name)
        self._model = SentenceTransformer(model_name)
        self._dimension = self._model.get_sentence_embedding_dimension()
        logger.info(
            "embedding_model_loaded",
            model=model_name,
            dimension=self._dimension,
        )

    @property
    def dimension(self) -> int:
        return self._dimension

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Encode texts using the local model.

        ``show_progress_bar=False`` suppresses tqdm output in worker logs.
        ``normalize_embeddings=True`` so cosine distance equals dot product.
        """
        embeddings = self._model.encode(
            texts,
            show_progress_bar=False,
            normalize_embeddings=True,
        )
        return embeddings.tolist()
