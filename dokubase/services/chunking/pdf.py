"""PDF chunker — extracts text via PyMuPDF, then applies sliding window.

PyMuPDF (``fitz``) reads PDF page by page. Each page's text is extracted,
pages are concatenated with page markers, then the plain text chunker
does the actual splitting.
"""

from __future__ import annotations

import fitz  # PyMuPDF

from dokubase.services.chunking.base import Chunk, ChunkingStrategy, register_chunker
from dokubase.services.chunking.plain import PlainTextChunker, _estimate_tokens


class PDFChunker:
    """PDF text extraction + sliding window chunking."""

    def __init__(self, *, chunk_size: int = 512, chunk_overlap: int = 64) -> None:
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self._text_chunker = PlainTextChunker(
            chunk_size=chunk_size, chunk_overlap=chunk_overlap
        )

    def chunk(self, text: str) -> list[Chunk]:
        """``text`` for PDF is actually the raw file bytes path or pre-extracted text.

        If ``text`` looks like extracted text (no null bytes), chunk directly.
        """
        if not text.strip():
            return []
        return self._text_chunker.chunk(text)

    @staticmethod
    def extract_text_from_bytes(pdf_bytes: bytes) -> str:
        """Extract plain text from raw PDF bytes.

        Called by the document processing pipeline before chunking.
        """
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        pages: list[str] = []
        for page_num, page in enumerate(doc, start=1):
            page_text = page.get_text("text")
            if page_text.strip():
                pages.append(f"[Page {page_num}]\n{page_text}")
        doc.close()
        return "\n\n".join(pages)


register_chunker(
    ["application/pdf"],
    PDFChunker,  # type: ignore[arg-type]
)
