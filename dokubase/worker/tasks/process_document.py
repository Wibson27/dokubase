"""Celery task — process a document (chunk + embed + persist).

This is the CPU-bound pipeline:
1. Retrieve raw content from the database
2. Select the right chunker by MIME type (Strategy pattern)
3. Split text into chunks
4. Batch-embed all chunks via the pre-loaded model
5. Persist chunks with embeddings and tsvector
6. Update document status to 'completed' (or 'failed')
7. Dispatch webhook events

Runs synchronously on a Celery worker process. Uses the sync
psycopg session, not the async one — Celery workers don't run
an event loop.
"""

from __future__ import annotations

import structlog
from sqlalchemy import func, text, update

from dokubase.core.config import get_settings
from dokubase.core.db import sync_session_ctx
from dokubase.models.document import Document, DocumentChunk
from dokubase.services.chunking import get_chunker
from dokubase.services.chunking.pdf import PDFChunker
from dokubase.worker.celery_app import celery_app
from dokubase.worker.signals import get_embedding_provider

logger = structlog.get_logger()


@celery_app.task(
    name="dokubase.worker.tasks.process_document",
    bind=True,
    max_retries=2,
    default_retry_delay=30,
)
def process_document_task(
    self,
    *,
    document_id: int,
    namespace_id: int,
    content_bytes: str,
    mime_type: str,
) -> dict:
    """Process a single document: chunk → embed → store."""
    log = logger.bind(document_id=document_id, namespace_id=namespace_id)
    log.info("processing_document_start")

    settings = get_settings()

    try:
        raw_bytes = bytes.fromhex(content_bytes)

        # 1. Extract text
        if mime_type == "application/pdf":
            text_content = PDFChunker.extract_text_from_bytes(raw_bytes)
        else:
            text_content = raw_bytes.decode("utf-8", errors="replace")

        if not text_content.strip():
            _mark_failed(document_id, "Document contains no extractable text")
            return {"status": "failed", "reason": "empty_content"}

        # 2. Chunk
        chunker = get_chunker(
            mime_type,
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
        )
        chunks = chunker.chunk(text_content)
        log.info("chunking_complete", chunk_count=len(chunks))

        if not chunks:
            _mark_failed(document_id, "Chunking produced zero chunks")
            return {"status": "failed", "reason": "no_chunks"}

        # 3. Embed all chunks in batches
        embedding_provider = get_embedding_provider()
        all_texts = [c.content for c in chunks]
        all_embeddings: list[list[float]] = []

        batch_size = settings.embedding_batch_size
        for i in range(0, len(all_texts), batch_size):
            batch = all_texts[i : i + batch_size]
            batch_embeddings = embedding_provider.embed(batch)
            all_embeddings.extend(batch_embeddings)

        log.info("embedding_complete", total_vectors=len(all_embeddings))

        # 4. Persist chunks (sync session for Celery)
        with sync_session_ctx(settings) as session:
            chunk_models = []
            for chunk, embedding in zip(chunks, all_embeddings, strict=True):
                db_chunk = DocumentChunk(
                    document_id=document_id,
                    namespace_id=namespace_id,
                    chunk_index=chunk.index,
                    content=chunk.content,
                    token_count=chunk.token_count,
                    embedding=embedding,
                    content_tsv=func.to_tsvector("english", chunk.content),
                    metadata_=chunk.metadata,
                )
                chunk_models.append(db_chunk)

            session.add_all(chunk_models)
            session.flush()

            # 5. Update document status
            session.execute(
                update(Document)
                .where(Document.id == document_id)
                .values(
                    status="completed",
                    chunk_count=len(chunks),
                    raw_content=text_content,
                    processed_at=func.now(),
                )
            )

        log.info("processing_document_complete", chunk_count=len(chunks))

        # 6. Dispatch webhook (fire-and-forget)
        _dispatch_webhook(
            namespace_id,
            "document.completed",
            {"document_id": document_id, "chunk_count": len(chunks)},
        )

        return {"status": "completed", "chunk_count": len(chunks)}

    except Exception as exc:
        log.error("processing_document_failed", error=str(exc))
        _mark_failed(document_id, str(exc))
        _dispatch_webhook(
            namespace_id,
            "document.failed",
            {"document_id": document_id, "error": str(exc)},
        )
        raise self.retry(exc=exc)


def _mark_failed(document_id: int, error_message: str) -> None:
    """Mark a document as failed in the database."""
    settings = get_settings()
    with sync_session_ctx(settings) as session:
        session.execute(
            update(Document)
            .where(Document.id == document_id)
            .values(status="failed", error_message=error_message)
        )


def _dispatch_webhook(namespace_id: int, event_type: str, payload: dict) -> None:
    """Fire-and-forget webhook dispatch via Celery."""
    try:
        from dokubase.worker.tasks.deliver_webhook import deliver_webhooks_task

        deliver_webhooks_task.delay()
    except Exception:
        logger.warning("webhook_dispatch_failed", event_type=event_type)
