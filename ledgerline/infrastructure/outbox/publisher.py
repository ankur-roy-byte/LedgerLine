"""Outbox publisher service.

Drains unpublished ``outbox`` rows into Redis Streams. The claim query uses
``FOR UPDATE SKIP LOCKED`` so multiple publisher replicas can run concurrently
without ever publishing the same row twice — each replica grabs a different
slice of the backlog. Consumers remain idempotent on ``event_id``, so even a
crash between ``XADD`` and the ``published_at`` update only risks a harmless
re-delivery.

The stream message is built directly from the joined ``events`` row so it is
byte-for-byte identical to what the old direct-publish path produced — existing
consumers need no changes.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from redis import Redis
from sqlalchemy import select
from sqlalchemy.orm import Session

from ledgerline.infrastructure.db.models import EventModel, OutboxModel
from ledgerline.logging import get_logger

log = get_logger("outbox.publisher")


def _stream_fields(event: EventModel) -> dict[str, str]:
    md = event.metadata_ or {}
    return {
        "global_seq": str(event.global_seq),
        "aggregate_type": event.aggregate_type,
        "aggregate_id": str(event.aggregate_id),
        "aggregate_version": str(event.aggregate_version),
        "event_type": event.event_type,
        "event_id": str(event.event_id),
        "occurred_at": md.get("occurred_at", ""),
        "correlation_id": md.get("correlation_id") or "",
        "causation_id": md.get("causation_id") or "",
        "payload": json.dumps(event.payload),
    }


class OutboxPublisher:
    def __init__(self, session: Session, redis: Redis, *, stream: str, batch_size: int = 100) -> None:
        self._session = session
        self._redis = redis
        self._stream = stream
        self._batch_size = batch_size

    def drain_once(self) -> int:
        """Publish one batch of unpublished rows. Returns the number published."""
        rows = (
            self._session.execute(
                select(OutboxModel, EventModel)
                .join(EventModel, EventModel.event_id == OutboxModel.event_id)
                .where(OutboxModel.published_at.is_(None))
                .order_by(OutboxModel.id)
                .limit(self._batch_size)
                .with_for_update(skip_locked=True, of=OutboxModel)
            )
            .all()
        )
        if not rows:
            return 0

        published = 0
        for outbox_row, event in rows:
            try:
                self._redis.xadd(self._stream, _stream_fields(event))
                outbox_row.published_at = datetime.now(timezone.utc)
                published += 1
            except Exception as exc:  # don't let one bad row stall the batch
                outbox_row.attempts += 1
                outbox_row.last_error = str(exc)[:500]
                log.error("outbox_publish_failed", outbox_id=outbox_row.id, error=str(exc))
        self._session.commit()
        return published

    def unpublished_count(self) -> int:
        from sqlalchemy import func

        return int(
            self._session.execute(
                select(func.count())
                .select_from(OutboxModel)
                .where(OutboxModel.published_at.is_(None))
            ).scalar()
            or 0
        )

    def oldest_unpublished_age_seconds(self) -> float:
        from sqlalchemy import func

        oldest = self._session.execute(
            select(func.min(OutboxModel.created_at)).where(OutboxModel.published_at.is_(None))
        ).scalar()
        if oldest is None:
            return 0.0
        return max(0.0, (datetime.now(timezone.utc) - oldest).total_seconds())
