"""In-memory adapters that structurally satisfy the application ports.

These let the application layer (command handlers, saga) be tested with the
*real* domain and the *real* repository/command-bus/UoW — only the slow edges
(Postgres, Redis) are swapped for dicts. No infrastructure required, so these
tests run in milliseconds like the domain tests.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Iterator, Sequence

from ledgerline.application.ports.event_store import (
    EventMetadata,
    StoredEvent,
    StoredSnapshot,
)
from ledgerline.application.ports.idempotency_store import StoredResponse
from ledgerline.application.ports.saga_store import TransferSagaState
from ledgerline.domain.events import Event
from ledgerline.domain.exceptions import ConcurrencyError


class FakeSession:
    """A no-op stand-in for a SQLAlchemy session (in-memory stores need no tx)."""

    def commit(self) -> None:  # noqa: D401
        pass

    def rollback(self) -> None:
        pass

    def remove(self) -> None:
        pass


class InMemoryEventStore:
    def __init__(self) -> None:
        self._by_aggregate: dict[uuid.UUID, list[StoredEvent]] = {}
        self._all: list[StoredEvent] = []
        self._snapshots: dict[uuid.UUID, StoredSnapshot] = {}
        self._pending: list[StoredEvent] = []
        self._seq = 0

    def append(
        self,
        aggregate_type: str,
        aggregate_id: uuid.UUID,
        expected_version: int,
        events: Sequence[Event],
        *,
        metadata: EventMetadata | None = None,
    ) -> list[StoredEvent]:
        stream = self._by_aggregate.setdefault(aggregate_id, [])
        current = stream[-1].aggregate_version if stream else 0
        if current != expected_version:
            raise ConcurrencyError(f"expected v{expected_version}, at v{current}")
        meta = metadata or EventMetadata()
        appended = []
        version = expected_version
        for ev in events:
            version += 1
            self._seq += 1
            se = StoredEvent(
                global_seq=self._seq,
                aggregate_type=aggregate_type,
                aggregate_id=aggregate_id,
                aggregate_version=version,
                event_type=ev.event_type,
                event=ev,
                metadata=meta,
                appended_at=datetime.now(timezone.utc),
            )
            stream.append(se)
            self._all.append(se)
            self._pending.append(se)
            appended.append(se)
        return appended

    def load_stream(self, aggregate_id: uuid.UUID, *, after_version: int = 0) -> list[StoredEvent]:
        return [
            se for se in self._by_aggregate.get(aggregate_id, []) if se.aggregate_version > after_version
        ]

    def load_stream_until(self, aggregate_id: uuid.UUID, *, until: datetime) -> list[StoredEvent]:
        return [se for se in self.load_stream(aggregate_id) if se.event.occurred_at <= until]

    def read_all(self, *, after_seq: int = 0, batch_size: int = 500) -> Iterator[StoredEvent]:
        for se in self._all:
            if se.global_seq > after_seq:
                yield se

    def load_snapshot(self, aggregate_id: uuid.UUID) -> StoredSnapshot | None:
        return self._snapshots.get(aggregate_id)

    def save_snapshot(self, aggregate_id: uuid.UUID, aggregate_version: int, state: dict[str, Any]) -> None:
        self._snapshots[aggregate_id] = StoredSnapshot(
            aggregate_id=aggregate_id,
            aggregate_version=aggregate_version,
            state=state,
            taken_at=datetime.now(timezone.utc),
        )

    def pop_pending(self) -> list[StoredEvent]:
        pending, self._pending = self._pending, []
        return pending


class InMemoryMessageBus:
    def __init__(self) -> None:
        self.published: list[StoredEvent] = []

    def publish(self, event: StoredEvent) -> str:
        self.published.append(event)
        return f"0-{len(self.published)}"

    def publish_many(self, events: list[StoredEvent]) -> None:
        self.published.extend(events)

    def events_of_type(self, event_type: str) -> list[StoredEvent]:
        return [e for e in self.published if e.event_type == event_type]


class InMemorySagaStore:
    def __init__(self) -> None:
        self._states: dict[uuid.UUID, TransferSagaState] = {}

    def get(self, transfer_id: uuid.UUID) -> TransferSagaState | None:
        return self._states.get(transfer_id)

    def create(self, state: TransferSagaState) -> None:
        self._states[state.transfer_id] = state

    def update(self, state: TransferSagaState) -> None:
        self._states[state.transfer_id] = state


class InMemoryAuthorizationStore:
    def __init__(self) -> None:
        self._records: dict = {}

    def get(self, auth_id):
        return self._records.get(auth_id)

    def create(self, record) -> None:
        self._records[record.auth_id] = record

    def update(self, record) -> None:
        self._records[record.auth_id] = record


class InMemoryScheduler:
    def __init__(self) -> None:
        self.scheduled: list[tuple[str, dict, object]] = []

    def schedule(self, command_type: str, payload: dict, at) -> None:
        self.scheduled.append((command_type, payload, at))


class InMemoryIdempotencyStore:
    def __init__(self) -> None:
        self._data: dict[str, StoredResponse | None] = {}

    def get(self, key: str) -> StoredResponse | None:
        value = self._data.get(key)
        return value if isinstance(value, StoredResponse) else None

    def begin(self, key: str) -> bool:
        if key in self._data:
            return False
        self._data[key] = None  # in-flight marker
        return True

    def store(self, key: str, response: StoredResponse) -> None:
        self._data[key] = response

    def release(self, key: str) -> None:
        self._data.pop(key, None)
