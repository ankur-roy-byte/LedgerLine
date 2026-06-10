"""``IEventStore`` port plus the persisted-event/-snapshot value types.

The ``StoredEvent`` is the *envelope*: a domain event wrapped with the metadata
that only the persistence boundary knows — the global sequence number, the
aggregate version assigned on append, and correlation/causation ids.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Iterator, Protocol, Sequence

from ledgerline.domain.events import Event


@dataclass(frozen=True)
class EventMetadata:
    correlation_id: str | None = None
    causation_id: str | None = None
    actor: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class StoredEvent:
    global_seq: int
    aggregate_type: str
    aggregate_id: uuid.UUID
    aggregate_version: int
    event_type: str
    event: Event
    metadata: EventMetadata
    appended_at: datetime


@dataclass(frozen=True)
class StoredSnapshot:
    aggregate_id: uuid.UUID
    aggregate_version: int
    state: dict[str, Any]
    taken_at: datetime


class IEventStore(Protocol):
    def append(
        self,
        aggregate_type: str,
        aggregate_id: uuid.UUID,
        expected_version: int,
        events: Sequence[Event],
        *,
        metadata: EventMetadata | None = None,
    ) -> list[StoredEvent]:
        """Append ``events`` iff the stream is still at ``expected_version``.

        Raises ``ConcurrencyError`` otherwise. Does NOT commit — the unit of
        work owns the transaction boundary. Appended events are buffered for the
        UoW to publish *after* commit (see ``pop_pending``).
        """
        ...

    def load_stream(
        self, aggregate_id: uuid.UUID, *, after_version: int = 0
    ) -> list[StoredEvent]:
        ...

    def load_stream_until(
        self, aggregate_id: uuid.UUID, *, until: datetime
    ) -> list[StoredEvent]:
        """All events for an aggregate with ``occurred_at <= until`` (time travel)."""
        ...

    def read_all(self, *, after_seq: int = 0, batch_size: int = 500) -> Iterator[StoredEvent]:
        """Stream the entire log in global order (projection rebuild)."""
        ...

    def load_snapshot(self, aggregate_id: uuid.UUID) -> StoredSnapshot | None:
        ...

    def save_snapshot(
        self, aggregate_id: uuid.UUID, aggregate_version: int, state: dict[str, Any]
    ) -> None:
        ...

    def pop_pending(self) -> list[StoredEvent]:
        """Return and clear events appended since the last pop (for publishing)."""
        ...
