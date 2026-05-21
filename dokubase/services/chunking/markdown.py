"""Markdown chunker — splits on headings, then applies sliding window.

Markdown documents have natural structure (headers). This chunker
first splits on ``# / ## / ###`` headings so each chunk stays within
a single section. If a section is still larger than ``chunk_size``,
it falls back to the plain text sliding window within that section.
"""

from __future__ import annotations

import re

from dokubase.services.chunking.base import Chunk, ChunkingStrategy, register_chunker
from dokubase.services.chunking.plain import PlainTextChunker, _estimate_tokens

_HEADING_RE = re.compile(r"^(#{1,3})\s+(.+)$", re.MULTILINE)


class MarkdownChunker:
    """Heading-aware chunker for Markdown content."""

    def __init__(self, *, chunk_size: int = 512, chunk_overlap: int = 64) -> None:
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self._fallback = PlainTextChunker(
            chunk_size=chunk_size, chunk_overlap=chunk_overlap
        )

    def chunk(self, text: str) -> list[Chunk]:
        if not text.strip():
            return []

        sections = self._split_by_headings(text)
        chunks: list[Chunk] = []
        idx = 0

        for heading, body in sections:
            section_text = f"{heading}\n{body}".strip() if heading else body.strip()
            if not section_text:
                continue

            if len(section_text) <= self.chunk_size:
                chunks.append(
                    Chunk(
                        index=idx,
                        content=section_text,
                        token_count=_estimate_tokens(section_text),
                        metadata={"heading": heading or ""},
                    )
                )
                idx += 1
            else:
                # Section too large — fall back to sliding window
                sub_chunks = self._fallback.chunk(section_text)
                for sc in sub_chunks:
                    chunks.append(
                        Chunk(
                            index=idx,
                            content=sc.content,
                            token_count=sc.token_count,
                            metadata={**sc.metadata, "heading": heading or ""},
                        )
                    )
                    idx += 1

        return chunks

    @staticmethod
    def _split_by_headings(text: str) -> list[tuple[str, str]]:
        """Split text into (heading, body) pairs."""
        matches = list(_HEADING_RE.finditer(text))
        if not matches:
            return [("", text)]

        sections: list[tuple[str, str]] = []

        # Content before the first heading
        if matches[0].start() > 0:
            preamble = text[: matches[0].start()].strip()
            if preamble:
                sections.append(("", preamble))

        for i, match in enumerate(matches):
            heading = match.group(0)
            start = match.end()
            end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
            body = text[start:end].strip()
            sections.append((heading, body))

        return sections


register_chunker(
    ["text/markdown", "text/x-markdown"],
    MarkdownChunker,  # type: ignore[arg-type]
)
