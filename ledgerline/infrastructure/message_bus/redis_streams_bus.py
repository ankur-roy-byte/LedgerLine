"""Redis Streams message bus — implements ``IMessageBus``.

Each appended event becomes one ``XADD`` to the events stream. The on-wire shape
is a flat field map (Redis Streams values are strings), with the business fields
JSON-encoded under ``payload``. ``decode_event`` rebuilds a full ``StoredEvent``
on the consumer side using the same serializer the event store uses, so a
projector works with real domain event objects, not dicts.

The correlation id rides along in the stream fields so a projection worker can
continue the same trace that started in the HTTP request.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime

from redis import Redis

from ledgerline.application.ports.event_store import EventMetadata, StoredEvent
from ledgerline.infrastructure.event_store.serializer import (
    deserialize_event,
    serialize_payload,
)


def encode_event(stored: StoredEvent) -> dict[str, str]:
    return {
        "global_seq": str(stored.global_seq),
        "aggregate_type": stored.aggregate_type,
        "aggregate_id": str(stored.aggregate_id),
        "aggregate_version": str(stored.aggregate_version),
        "event_type": stored.event_type,
        "event_id": str(stored.event.event_id),
        "occurred_at": stored.event.occurred_at.isoformat(),
        "correlation_id": stored.metadata.correlation_id or "",
        "causation_id": stored.metadata.causation_id or "",
        "payload": json.dumps(serialize_payload(stored.event)),
    }


def decode_event(fields: dict[str, str]) -> StoredEvent:
    event = deserialize_event(
        fields["event_type"],
        event_id=uuid.UUID(fields["event_id"]),
        aggregate_id=uuid.UUID(fields["aggregate_id"]),
        occurred_at=datetime.fromisoformat(fields["occurred_at"]),
        payload=json.loads(fields["payload"]),
    )
    return StoredEvent(
        global_seq=int(fields["global_seq"]),
        aggregate_type=fields["aggregate_type"],
        aggregate_id=uuid.UUID(fields["aggregate_id"]),
        aggregate_version=int(fields["aggregate_version"]),
        event_type=fields["event_type"],
        event=event,
        metadata=EventMetadata(
            correlation_id=fields.get("correlation_id") or None,
            causation_id=fields.get("causation_id") or None,
        ),
        appended_at=event.occurred_at,
    )


class RedisStreamsBus:
    def __init__(self, redis: Redis, stream: str) -> None:
        self._redis = redis
        self._stream = stream

    def publish(self, event: StoredEvent) -> str:
        return self._redis.xadd(self._stream, encode_event(event))

    def publish_many(self, events: list[StoredEvent]) -> None:
        pipe = self._redis.pipeline()
        for event in events:
            pipe.xadd(self._stream, encode_event(event))
        pipe.execute()
