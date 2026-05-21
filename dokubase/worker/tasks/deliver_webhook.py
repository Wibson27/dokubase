"""Celery task — deliver pending webhooks with exponential backoff.

Delivery semantics:
- HMAC-SHA256 signature in ``X-Dokubase-Signature`` header
- Exponential backoff: 10s × 3^attempt (10s, 30s, 90s, 270s, 810s)
- Max 5 attempts per delivery
- 10-second HTTP timeout per attempt
"""

from __future__ import annotations

import hashlib
import hmac
import json
from datetime import datetime, timedelta, timezone

import httpx
import structlog
from sqlalchemy import select

from dokubase.core.config import get_settings
from dokubase.core.db import sync_session_ctx
from dokubase.models.webhook import WebhookDelivery, WebhookEndpoint
from dokubase.worker.celery_app import celery_app

logger = structlog.get_logger()

BACKOFF_BASE_SECONDS = 10
BACKOFF_MULTIPLIER = 3


def _compute_signature(payload_bytes: bytes, secret: str) -> str:
    """HMAC-SHA256 signature for webhook payload verification."""
    return hmac.HMAC(
        secret.encode(),
        payload_bytes,
        hashlib.sha256,
    ).hexdigest()


@celery_app.task(
    name="dokubase.worker.tasks.deliver_webhook",
    bind=True,
    max_retries=0,  # We handle retries via the delivery table, not Celery retries
)
def deliver_webhooks_task(self) -> dict:
    """Process all pending webhook deliveries."""
    settings = get_settings()
    delivered = 0
    failed = 0

    with sync_session_ctx(settings) as session:
        now = datetime.now(timezone.utc)
        stmt = (
            select(WebhookDelivery)
            .where(
                WebhookDelivery.status == "pending",
                WebhookDelivery.next_retry_at <= now,
                WebhookDelivery.attempts < WebhookDelivery.max_attempts,
            )
            .order_by(WebhookDelivery.next_retry_at)
            .limit(50)
        )
        deliveries = session.execute(stmt).scalars().all()

        for delivery in deliveries:
            endpoint = session.get(WebhookEndpoint, delivery.webhook_id)
            if endpoint is None or not endpoint.is_active:
                delivery.status = "cancelled"
                continue

            log = logger.bind(
                delivery_id=delivery.id,
                endpoint_url=endpoint.url,
                attempt=delivery.attempts + 1,
            )

            payload_bytes = json.dumps(delivery.payload, default=str).encode()
            signature = _compute_signature(payload_bytes, endpoint.secret)

            try:
                with httpx.Client(timeout=settings.webhook_timeout_seconds) as client:
                    response = client.post(
                        endpoint.url,
                        content=payload_bytes,
                        headers={
                            "Content-Type": "application/json",
                            "X-Dokubase-Signature": f"sha256={signature}",
                            "X-Dokubase-Event": delivery.event_type,
                        },
                    )
                    response.raise_for_status()

                delivery.status = "delivered"
                delivery.delivered_at = datetime.now(timezone.utc)
                delivery.attempts += 1
                delivered += 1
                log.info("webhook_delivered", status_code=response.status_code)

            except Exception as exc:
                delivery.attempts += 1
                delivery.last_error = str(exc)[:1024]

                if delivery.attempts >= delivery.max_attempts:
                    delivery.status = "failed"
                    failed += 1
                    log.warning(
                        "webhook_permanently_failed",
                        attempts=delivery.attempts,
                        error=str(exc),
                    )
                else:
                    # Exponential backoff: 10 * 3^attempt
                    delay = BACKOFF_BASE_SECONDS * (
                        BACKOFF_MULTIPLIER ** (delivery.attempts - 1)
                    )
                    delivery.next_retry_at = datetime.now(timezone.utc) + timedelta(
                        seconds=delay
                    )
                    log.info(
                        "webhook_retry_scheduled",
                        next_retry_seconds=delay,
                        attempt=delivery.attempts,
                    )

    return {"delivered": delivered, "failed": failed}
