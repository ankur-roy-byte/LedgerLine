"""``ISagaStore`` port + the transfer saga's persistent state.

Unlike an aggregate, the saga is a *process manager*: it is not event-sourced,
it has plain mutable state and a status machine. Its persisted ``processed_event_ids``
makes each step idempotent under at-least-once message redelivery.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Protocol

# Saga status machine:
#   INITIATED → DEBITED → COMPLETED
#                      ↘ FAILED (after compensation)
STATUS_INITIATED = "INITIATED"
STATUS_DEBITED = "DEBITED"
STATUS_COMPLETED = "COMPLETED"
STATUS_FAILED = "FAILED"


@dataclass
class TransferSagaState:
    transfer_id: uuid.UUID
    from_account_id: uuid.UUID
    to_account_id: uuid.UUID
    amount: Decimal
    currency: str
    status: str = STATUS_INITIATED
    reason: str | None = None
    processed_event_ids: set[str] = field(default_factory=set)

    def already_processed(self, event_id: uuid.UUID | str) -> bool:
        return str(event_id) in self.processed_event_ids

    def mark_processed(self, event_id: uuid.UUID | str) -> None:
        self.processed_event_ids.add(str(event_id))


class ISagaStore(Protocol):
    def get(self, transfer_id: uuid.UUID) -> TransferSagaState | None: ...
    def create(self, state: TransferSagaState) -> None: ...
    def update(self, state: TransferSagaState) -> None: ...
