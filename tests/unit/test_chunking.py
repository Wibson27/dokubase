"""Unit tests for document chunking strategies.

Tests the plain text and markdown chunkers. PDF chunker's text
extraction requires PyMuPDF which needs actual PDF bytes — those
tests belong in integration.
"""

from dokubase.services.chunking.base import Chunk, get_chunker
from dokubase.services.chunking.markdown import MarkdownChunker
from dokubase.services.chunking.plain import PlainTextChunker, _estimate_tokens


class TestEstimateTokens:
    def test_empty(self):
        assert _estimate_tokens("") == 1  # min 1

    def test_short(self):
        assert _estimate_tokens("hello") == 1

    def test_normal(self):
        text = "This is a sentence with about eight words."
        tokens = _estimate_tokens(text)
        # ~43 chars / 4 ≈ 10
        assert 8 <= tokens <= 15


class TestPlainTextChunker:
    def test_short_text_single_chunk(self):
        chunker = PlainTextChunker(chunk_size=100, chunk_overlap=10)
        chunks = chunker.chunk("Hello world.")
        assert len(chunks) == 1
        assert chunks[0].content == "Hello world."
        assert chunks[0].index == 0

    def test_empty_text(self):
        chunker = PlainTextChunker(chunk_size=100, chunk_overlap=10)
        assert chunker.chunk("") == []
        assert chunker.chunk("   ") == []

    def test_long_text_splits(self):
        text = "Word " * 200  # 1000 chars
        chunker = PlainTextChunker(chunk_size=100, chunk_overlap=20)
        chunks = chunker.chunk(text)
        assert len(chunks) > 1

        # Chunks should be indexed sequentially
        for i, chunk in enumerate(chunks):
            assert chunk.index == i

    def test_overlap_creates_shared_content(self):
        # Create text that's exactly 2 chunks with overlap
        text = "A" * 150
        chunker = PlainTextChunker(chunk_size=100, chunk_overlap=30)
        chunks = chunker.chunk(text)
        assert len(chunks) >= 2

    def test_metadata_has_char_positions(self):
        chunker = PlainTextChunker(chunk_size=100, chunk_overlap=10)
        chunks = chunker.chunk("Hello world. This is a test.")
        assert "char_start" in chunks[0].metadata
        assert "char_end" in chunks[0].metadata

    def test_chunk_dataclass(self):
        c = Chunk(index=0, content="hello", token_count=1, metadata={})
        assert c.index == 0
        assert c.content == "hello"


class TestMarkdownChunker:
    def test_splits_on_headings(self):
        text = "# Section 1\nContent one.\n\n## Section 2\nContent two."
        chunker = MarkdownChunker(chunk_size=500, chunk_overlap=0)
        chunks = chunker.chunk(text)
        assert len(chunks) == 2
        assert "Section 1" in chunks[0].content
        assert "Section 2" in chunks[1].content

    def test_preserves_heading_in_metadata(self):
        text = "# Title\nSome content here."
        chunker = MarkdownChunker(chunk_size=500, chunk_overlap=0)
        chunks = chunker.chunk(text)
        assert chunks[0].metadata["heading"] == "# Title"

    def test_preamble_before_first_heading(self):
        text = "Preamble content.\n\n# First Heading\nBody text."
        chunker = MarkdownChunker(chunk_size=500, chunk_overlap=0)
        chunks = chunker.chunk(text)
        assert len(chunks) == 2
        assert "Preamble" in chunks[0].content

    def test_large_section_falls_back_to_sliding_window(self):
        body = "X" * 600
        text = f"# Big Section\n{body}"
        chunker = MarkdownChunker(chunk_size=100, chunk_overlap=10)
        chunks = chunker.chunk(text)
        assert len(chunks) > 1

    def test_empty_markdown(self):
        chunker = MarkdownChunker(chunk_size=100, chunk_overlap=10)
        assert chunker.chunk("") == []

    def test_no_headings_treated_as_plain(self):
        text = "Just some plain text without any markdown headings."
        chunker = MarkdownChunker(chunk_size=500, chunk_overlap=0)
        chunks = chunker.chunk(text)
        assert len(chunks) == 1
        assert chunks[0].metadata["heading"] == ""


class TestChunkerRegistry:
    def test_plain_text_registered(self):
        chunker = get_chunker("text/plain")
        assert isinstance(chunker, PlainTextChunker)

    def test_markdown_registered(self):
        chunker = get_chunker("text/markdown")
        assert isinstance(chunker, MarkdownChunker)

    def test_unknown_mime_raises(self):
        import pytest

        from dokubase.core.exceptions import UnsupportedDocumentType

        with pytest.raises(UnsupportedDocumentType):
            get_chunker("application/vnd.unknown")

    def test_custom_sizes_passed(self):
        chunker = get_chunker("text/plain", chunk_size=256, chunk_overlap=32)
        assert chunker.chunk_size == 256
        assert chunker.chunk_overlap == 32
