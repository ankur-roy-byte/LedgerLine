"""Projection runner — fans one stored event out to interested projectors.

Each projector declares the event types it ``handles`` and is idempotent on its
own row (via ``last_event_seq`` or a unique ``event_id``). The runner is reused
by both the live worker (consuming Redis Streams) and the
``projections:rebuild`` CLI (replaying the event store from seq 0).
"""
from __future__ import annotations

from typing import Protocol

from sqlalchemy.orm import Session

from ledgerline.application.ports.event_store import StoredEvent


class Projector(Protocol):
    name: str
    handles: set[str]

    def apply(self, session: Session, event: StoredEvent) -> None: ...


class ProjectionRunner:
    def __init__(self, projectors: list[Projector]) -> None:
        self._projectors = projectors

    def projector(self, name: str) -> Projector | None:
        return next((p for p in self._projectors if p.name == name), None)

    def handle(self, session: Session, event: StoredEvent) -> None:
        for projector in self._projectors:
            if event.event_type in projector.handles:
                projector.apply(session, event)
