"""Document chunking — strategy pattern with a MIME-type registry.

Each chunker implements ``ChunkingStrategy`` and is registered for the
MIME types it handles. The registry returns the right chunker when the
document service asks for one by MIME type.

This is the Strategy pattern: the algorithm (how to split text) varies
by document format, but the interface is identical. The service calls
``chunker.chunk(text)`` without knowing or caring which strategy runs.
"""

from dokubase.services.chunking.base import ChunkingStrategy, get_chunker
from dokubase.services.chunking.markdown import MarkdownChunker
from dokubase.services.chunking.plain import PlainTextChunker

# PDF chunker requires PyMuPDF — import lazily so the module works
# in environments where PyMuPDF is not installed (e.g. unit tests).
try:
    from dokubase.services.chunking.pdf import PDFChunker
except ImportError:
    PDFChunker = None  # type: ignore[assignment,misc]

__all__ = [
    "ChunkingStrategy",
    "get_chunker",
    "MarkdownChunker",
    "PDFChunker",
    "PlainTextChunker",
]
