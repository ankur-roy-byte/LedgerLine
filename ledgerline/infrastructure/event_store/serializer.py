"""Event ↔ JSON (de)serialization.

The domain event's *business* fields become the ``payload`` JSONB column; the
identity/time fields (``event_id``, ``aggregate_id``, ``occurred_at``) are stored
as their own columns/metadata. Reconstruction is driven by the event's dataclass
type hints, so adding a field to an event needs no serializer changes.
"""
from __future__ import annotations

import uuid
from dataclasses import fields
from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Any, get_type_hints

from ledgerline.domain.events import EVENT_TYPES, Event
from ledgerline.domain.value_objects import Currency

# Stored as columns/metadata, not inside the payload blob.
_ENVELOPE_FIELDS = {"event_id", "aggregate_id", "occurred_at"}


def _to_jsonable(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, datetime):
        return value.isoformat()
    return value


def serialize_payload(event: Event) -> dict[str, Any]:
    return {
        f.name: _to_jsonable(getattr(event, f.name))
        for f in fields(event)
        if f.name not in _ENVELOPE_FIELDS
    }


def _coerce(hint: Any, raw: Any) -> Any:
    if raw is None:
        return None
    # Unwrap Optional[...] / unions to the first non-None arg.
    args = getattr(hint, "__args__", None)
    if args:
        hint = next((a for a in args if a is not type(None)), hint)  # noqa: E721
    if hint is Decimal:
        return Decimal(str(raw))
    if hint is uuid.UUID:
        return raw if isinstance(raw, uuid.UUID) else uuid.UUID(str(raw))
    if isinstance(hint, type) and issubclass(hint, Currency):
        return Currency.parse(raw)
    if hint is datetime and isinstance(raw, str):
        return datetime.fromisoformat(raw)
    if hint is bool:
        return bool(raw)
    return raw


def deserialize_event(
    event_type: str,
    *,
    event_id: uuid.UUID,
    aggregate_id: uuid.UUID,
    occurred_at: datetime,
    payload: dict[str, Any],
) -> Event:
    cls = EVENT_TYPES.get(event_type)
    if cls is None:
        raise ValueError(f"Unknown event type: {event_type!r}")
    hints = get_type_hints(cls)
    kwargs = {name: _coerce(hints.get(name), raw) for name, raw in payload.items()}
    return cls(
        event_id=event_id,
        aggregate_id=aggregate_id,
        occurred_at=occurred_at,
        **kwargs,
    )
