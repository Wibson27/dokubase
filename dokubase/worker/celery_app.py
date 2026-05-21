"""Celery application factory.

Configured for CPU-bound embedding work:
- ``worker_prefetch_multiplier=1`` — one task at a time per process
- ``task_acks_late=True`` — re-deliver on crash
- Separate queues for documents (heavy) and webhooks (light)
"""

from __future__ import annotations

from celery import Celery

from dokubase.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "dokubase",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_reject_on_worker_lost=True,
    task_soft_time_limit=600,
    task_time_limit=660,
    task_default_queue="documents",
    task_routes={
        "dokubase.worker.tasks.process_document": {"queue": "documents"},
        "dokubase.worker.tasks.deliver_webhook": {"queue": "webhooks"},
    },
    include=[
        "dokubase.worker.tasks.process_document",
        "dokubase.worker.tasks.deliver_webhook",
    ],
)
