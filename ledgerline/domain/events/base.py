"""Event base class and domain clock.

Every event is a frozen, keyword-only dataclass. ``kw_only=True`` lets concrete
events add required business fields *after* the base's defaulted fields without
the classic "non-default argument follows default argument" error.

What lives on the event vs. the envelope
----------------------------------------
The domain event carries identity (``event_id``), the aggregate it belongs to
(``aggregate_id``), and domain time (``occurred_at``). The *envelope* metadata —
``aggregate_version``, ``correlation_id``, ``causation_id``, ``actor`` — is
assigned at the persistence boundary (see the event store), because the version
is only known once we know the expected version of the stream we append to.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone


def utcnow() -> datetime:
    """Single source of 'now' for the domain (freezegun-friendly)."""
    return datetime.now(timezone.utc)


@dataclass(frozen=True, kw_only=True)
class Event:
    aggregate_id: uuid.UUID
    event_id: uuid.UUID = field(default_factory=uuid.uuid4)
    occurred_at: datetime = field(default_factory=utcnow)

    @property
    def event_type(self) -> str:
        return type(self).__name__
