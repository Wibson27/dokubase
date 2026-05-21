"""Chunking strategy protocol and MIME-type registry.

New chunkers register themselves at import time by calling
``register_chunker`` with the MIME types they handle.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from dokubase.core.exceptions import UnsupportedDocumentType


@dataclass(frozen=True, slots=True)
class Chunk:
    """A single chunk of text extracted from a document."""

    index: int
    content: str
    token_count: int
    metadata: dict


@runtime_checkable
class ChunkingStrategy(Protocol):
    """Contract for all document chunkers."""

    def chunk(self, text: str) -> list[Chunk]:
        """Split input text into a list of ``Chunk`` objects."""
        ...


# ── Registry ─────────────────────────────────────────────────────────

_REGISTRY: dict[str, type[ChunkingStrategy]] = {}


def register_chunker(mime_types: list[str], cls: type[ChunkingStrategy]) -> None:
    """Register a chunker class for one or more MIME types."""
    for mt in mime_types:
        _REGISTRY[mt] = cls


def get_chunker(
    mime_type: str, *, chunk_size: int = 512, chunk_overlap: int = 64
) -> ChunkingStrategy:
    """Return a chunker instance for the given MIME type.

    Raises ``UnsupportedDocumentType`` if no chunker is registered.
    """
    cls = _REGISTRY.get(mime_type)
    if cls is None:
        raise UnsupportedDocumentType(
            f"No chunker registered for MIME type: {mime_type}"
        )
    return cls(chunk_size=chunk_size, chunk_overlap=chunk_overlap)  # type: ignore[call-arg]
