"""The Card aggregate — lifecycle plus authorization decisions.

A Card belongs to one Account (and shares its currency). The card owns its own
status machine; the *money* side of an authorization (placing/releasing a hold,
settling to a withdrawal) lives on the Account aggregate and is coordinated by
the authorization handler/saga.

We never store a full PAN — only ``last_four`` (PCI-DSS).

    INACTIVE ──activate──▶ ACTIVE ⇄ LOCKED          (terminal: CANCELLED)
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Iterable

from ledgerline.domain.events import Event
from ledgerline.domain.events.card_events import (
    CardActivated,
    CardCancelled,
    CardIssued,
    CardLocked,
    CardUnlocked,
)
from ledgerline.domain.exceptions import DomainError, InvalidCardStateError

CARD_INACTIVE = "INACTIVE"
CARD_ACTIVE = "ACTIVE"
CARD_LOCKED = "LOCKED"
CARD_CANCELLED = "CANCELLED"


class Card:
    def __init__(self, card_id: uuid.UUID) -> None:
        self.id: uuid.UUID = card_id
        self.account_id: uuid.UUID | None = None
        self.last_four: str | None = None
        self.expires_at: datetime | None = None
        self.status: str = CARD_INACTIVE
        self.version: int = 0
        self.changes: list[Event] = []

    @classmethod
    def load(cls, card_id: uuid.UUID, events: Iterable[Event]) -> "Card":
        card = cls(card_id)
        for event in events:
            card.apply(event)
        return card

    def apply(self, event: Event) -> None:
        match event:
            case CardIssued():
                self.account_id = event.account_id
                self.last_four = event.last_four
                self.expires_at = event.expires_at
                self.status = CARD_INACTIVE
            case CardActivated():
                self.status = CARD_ACTIVE
            case CardLocked():
                self.status = CARD_LOCKED
            case CardUnlocked():
                self.status = CARD_ACTIVE
            case CardCancelled():
                self.status = CARD_CANCELLED
            case _:
                raise DomainError(f"Card cannot apply {type(event).__name__}")
        self.version += 1

    # --- lifecycle commands ---
    def issue(self, account_id: uuid.UUID, last_four: str, expires_at: datetime) -> None:
        if self.version != 0:
            raise InvalidCardStateError(f"Card {self.id} already issued")
        self._record(
            CardIssued(
                aggregate_id=self.id,
                card_id=self.id,
                account_id=account_id,
                last_four=last_four,
                expires_at=expires_at,
            )
        )

    def activate(self) -> None:
        self._require_status(CARD_INACTIVE, "activate")
        self._record(CardActivated(aggregate_id=self.id, card_id=self.id))

    def lock(self, reason: str) -> None:
        self._require_status(CARD_ACTIVE, "lock")
        self._record(CardLocked(aggregate_id=self.id, card_id=self.id, reason=reason))

    def unlock(self) -> None:
        self._require_status(CARD_LOCKED, "unlock")
        self._record(CardUnlocked(aggregate_id=self.id, card_id=self.id))

    def cancel(self) -> None:
        if self.status == CARD_CANCELLED:
            raise InvalidCardStateError("Card already cancelled")
        if self.version == 0:
            raise InvalidCardStateError("Card not issued")
        self._record(CardCancelled(aggregate_id=self.id, card_id=self.id))

    # --- repository protocol ---
    def pull_changes(self) -> list[Event]:
        changes, self.changes = self.changes, []
        return changes

    @property
    def is_active(self) -> bool:
        return self.status == CARD_ACTIVE

    # --- internals ---
    def _record(self, event: Event) -> None:
        self.apply(event)
        self.changes.append(event)

    def _require_status(self, expected: str, action: str) -> None:
        if self.status != expected:
            raise InvalidCardStateError(f"Cannot {action} a card in status {self.status}")

    def __repr__(self) -> str:
        return f"Card(id={self.id}, status={self.status}, v={self.version})"
