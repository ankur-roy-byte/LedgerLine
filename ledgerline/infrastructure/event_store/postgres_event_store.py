"""PostgreSQL event store — implements ``IEventStore``.

Append uses optimistic concurrency two ways, belt-and-braces:

1. a fast pre-check (``SELECT max(version)``) for a friendly error, and
2. the ``UNIQUE (aggregate_id, aggregate_version)`` constraint as the ultimate
   race guard — if two writers both think the next version is N, exactly one
   ``INSERT`` survives and the loser gets an ``IntegrityError`` which we surface
   as ``ConcurrencyError``.

The store does NOT commit; the unit of work owns the transaction.

Transactional outbox
--------------------
Each appended event also writes a row to the ``outbox`` table *in the same
transaction*. That makes "the event happened" and "we intend to publish it"
atomically durable — no dual-write between Postgres and Redis on the request
path. A separate outbox publisher worker drains unpublished rows into Redis
Streams (at-least-once; consumers are idempotent on ``event_id``).
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Iterator, Sequence

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ledgerline.application.ports.event_store import (
    EventMetadata,
    StoredEvent,
    StoredSnapshot,
)
from ledgerline.domain.events import Event
from ledgerline.domain.exceptions import ConcurrencyError
from ledgerline.infrastructure.db.models import EventModel, OutboxModel, SnapshotModel
from ledgerline.infrastructure.event_store.serializer import (
    deserialize_event,
    serialize_payload,
)


class PostgresEventStore:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._pending: list[StoredEvent] = []

    # ------------------------------------------------------------------ #
    # append
    # ------------------------------------------------------------------ #
    def append(
        self,
        aggregate_type: str,
        aggregate_id: uuid.UUID,
        expected_version: int,
        events: Sequence[Event],
        *,
        metadata: EventMetadata | None = None,
    ) -> list[StoredEvent]:
        if not events:
            return []
        meta = metadata or EventMetadata()

        current = self._session.execute(
            select(func.max(EventModel.aggregate_version)).where(
                EventModel.aggregate_id == aggregate_id
            )
        ).scalar() or 0
        if current != expected_version:
            raise ConcurrencyError(
                f"{aggregate_type} {aggregate_id}: expected v{expected_version}, "
                f"stream is at v{current}"
            )

        rows: list[tuple[EventModel, Event, int]] = []
        version = expected_version
        for ev in events:
            version += 1
            payload = serialize_payload(ev)
            metadata_json = self._metadata_json(ev, meta)
            row = EventModel(
                event_id=ev.event_id,
                aggregate_type=aggregate_type,
                aggregate_id=aggregate_id,
                aggregate_version=version,
                event_type=ev.event_type,
                payload=payload,
                metadata_=metadata_json,
            )
            self._session.add(row)
            # Outbox row in the SAME transaction — atomic with the event.
            self._session.add(
                OutboxModel(
                    event_id=ev.event_id,
                    aggregate_id=aggregate_id,
                    event_type=ev.event_type,
                    payload=payload,
                    metadata_=metadata_json,
                )
            )
            rows.append((row, ev, version))

        try:
            self._session.flush()  # assigns global_seq; trips the unique constraint
        except IntegrityError as exc:
            raise ConcurrencyError(
                f"Concurrent append to {aggregate_type} {aggregate_id}"
            ) from exc

        appended: list[StoredEvent] = []
        for row, ev, version in rows:
            stored = StoredEvent(
                global_seq=row.global_seq,
                aggregate_type=aggregate_type,
                aggregate_id=aggregate_id,
                aggregate_version=version,
                event_type=ev.event_type,
                event=ev,
                metadata=meta,
                appended_at=row.appended_at or datetime.now(timezone.utc),
            )
            appended.append(stored)
            self._pending.append(stored)
        return appended

    # ------------------------------------------------------------------ #
    # reads
    # ------------------------------------------------------------------ #
    def load_stream(self, aggregate_id: uuid.UUID, *, after_version: int = 0) -> list[StoredEvent]:
        rows = (
            self._session.execute(
                select(EventModel)
                .where(
                    EventModel.aggregate_id == aggregate_id,
                    EventModel.aggregate_version > after_version,
                )
                .order_by(EventModel.aggregate_version)
            )
            .scalars()
            .all()
        )
        return [self._to_stored(r) for r in rows]

    def load_stream_until(self, aggregate_id: uuid.UUID, *, until: datetime) -> list[StoredEvent]:
        # Filter by *domain* time (occurred_at), not append time. Per-aggregate
        # streams are bounded, so filtering in Python is fine and exact.
        return [e for e in self.load_stream(aggregate_id) if e.event.occurred_at <= until]

    def read_all(self, *, after_seq: int = 0, batch_size: int = 500) -> Iterator[StoredEvent]:
        last = after_seq
        while True:
            rows = (
                self._session.execute(
                    select(EventModel)
                    .where(EventModel.global_seq > last)
                    .order_by(EventModel.global_seq)
                    .limit(batch_size)
                )
                .scalars()
                .all()
            )
            if not rows:
                return
            for r in rows:
                yield self._to_stored(r)
                last = r.global_seq

    def load_snapshot(self, aggregate_id: uuid.UUID) -> StoredSnapshot | None:
        row = self._session.get(SnapshotModel, aggregate_id)
        if row is None:
            return None
        return StoredSnapshot(
            aggregate_id=row.aggregate_id,
            aggregate_version=row.aggregate_version,
            state=row.state,
            taken_at=row.taken_at,
        )

    def save_snapshot(
        self, aggregate_id: uuid.UUID, aggregate_version: int, state: dict[str, Any]
    ) -> None:
        row = self._session.get(SnapshotModel, aggregate_id)
        if row is None:
            self._session.add(
                SnapshotModel(
                    aggregate_id=aggregate_id, aggregate_version=aggregate_version, state=state
                )
            )
        else:
            row.aggregate_version = aggregate_version
            row.state = state
            row.taken_at = datetime.now(timezone.utc)

    # ------------------------------------------------------------------ #
    # pending (for the UoW to publish after commit)
    # ------------------------------------------------------------------ #
    def pop_pending(self) -> list[StoredEvent]:
        pending, self._pending = self._pending, []
        return pending

    # ------------------------------------------------------------------ #
    # internals
    # ------------------------------------------------------------------ #
    @staticmethod
    def _metadata_json(event: Event, meta: EventMetadata) -> dict[str, Any]:
        return {
            "correlation_id": meta.correlation_id,
            "causation_id": meta.causation_id,
            "actor": meta.actor,
            "occurred_at": event.occurred_at.isoformat(),
            **meta.extra,
        }

    def _to_stored(self, row: EventModel) -> StoredEvent:
        md = dict(row.metadata_ or {})
        occurred_at = datetime.fromisoformat(md["occurred_at"])
        event = deserialize_event(
            row.event_type,
            event_id=row.event_id,
            aggregate_id=row.aggregate_id,
            occurred_at=occurred_at,
            payload=row.payload,
        )
        meta = EventMetadata(
            correlation_id=md.get("correlation_id"),
            causation_id=md.get("causation_id"),
            actor=md.get("actor"),
            extra={
                k: v
                for k, v in md.items()
                if k not in {"correlation_id", "causation_id", "actor", "occurred_at"}
            },
        )
        return StoredEvent(
            global_seq=row.global_seq,
            aggregate_type=row.aggregate_type,
            aggregate_id=row.aggregate_id,
            aggregate_version=row.aggregate_version,
            event_type=row.event_type,
            event=event,
            metadata=meta,
            appended_at=row.appended_at,
        )
