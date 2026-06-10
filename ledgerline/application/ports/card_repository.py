"""``ICardRepository`` port — load/save the Card aggregate via events."""
from __future__ import annotations

import uuid
from typing import Protocol

from ledgerline.domain.aggregates import Card


class ICardRepository(Protocol):
    def load(self, card_id: uuid.UUID) -> Card:
        ...

    def get_if_exists(self, card_id: uuid.UUID) -> Card | None:
        ...

    def save(self, card: Card) -> None:
        ...
