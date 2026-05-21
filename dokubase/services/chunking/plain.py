"""Plain text chunker — sliding window over character boundaries.

Splits text into chunks of approximately ``chunk_size`` characters
with ``chunk_overlap`` character overlap. Breaks at sentence boundaries
when possible (period + space or newline).
"""

from __future__ import annotations

import re

from dokubase.services.chunking.base import Chunk, ChunkingStrategy, register_chunker

_SENTENCE_BOUNDARY = re.compile(r"(?<=[.!?])\s+|\n{2,}")


def _estimate_tokens(text: str) -> int:
    """Rough token estimate: ~4 characters per token for English text."""
    return max(1, len(text) // 4)


class PlainTextChunker:
    """Character-level sliding window chunker for plain text."""

    def __init__(self, *, chunk_size: int = 512, chunk_overlap: int = 64) -> None:
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    def chunk(self, text: str) -> list[Chunk]:
        if not text.strip():
            return []

        chunks: list[Chunk] = []
        start = 0
        idx = 0

        while start < len(text):
            end = start + self.chunk_size

            # Try to break at a sentence boundary within the last 20% of the chunk
            if end < len(text):
                search_start = start + int(self.chunk_size * 0.8)
                segment = text[search_start:end]
                match = None
                for match in _SENTENCE_BOUNDARY.finditer(segment):
                    pass  # Get the last match in the window
                if match:
                    end = search_start + match.end()

            content = text[start:end].strip()
            if content:
                chunks.append(
                    Chunk(
                        index=idx,
                        content=content,
                        token_count=_estimate_tokens(content),
                        metadata={"char_start": start, "char_end": end},
                    )
                )
                idx += 1

            start = end - self.chunk_overlap
            if start >= len(text):
                break

        return chunks


# Self-register for text MIME types
register_chunker(
    ["text/plain", "application/octet-stream"],
    PlainTextChunker,  # type: ignore[arg-type]
)
