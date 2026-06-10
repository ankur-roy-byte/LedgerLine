"""Card repository — load via replay, save via append."""
from __future__ import annotations

import uuid
from typing import Callable

from ledgerline.application.ports.event_store import EventMetadata, IEventStore
from ledgerline.domain.aggregates import Card
from ledgerline.domain.exceptions import AggregateNotFoundError

AGGREGATE_TYPE = "Card"

MetadataProvider = Callable[[], EventMetadata]


class CardRepository:
    def __init__(
        self, event_store: IEventStore, *, metadata_provider: MetadataProvider | None = None
    ) -> None:
        self._store = event_store
        self._metadata_provider = metadata_provider

    def load(self, card_id: uuid.UUID) -> Card:
        card = self.get_if_exists(card_id)
        if card is None:
            raise AggregateNotFoundError(f"Card {card_id} does not exist")
        return card

    def get_if_exists(self, card_id: uuid.UUID) -> Card | None:
        stored = self._store.load_stream(card_id)
        if not stored:
            return None
        card = Card(card_id)
        for se in stored:
            card.apply(se.event)
        return card

    def save(self, card: Card, *, metadata: EventMetadata | None = None) -> None:
        changes = card.pull_changes()
        if not changes:
            return
        expected_version = card.version - len(changes)
        if metadata is None and self._metadata_provider is not None:
            metadata = self._metadata_provider()
        self._store.append(AGGREGATE_TYPE, card.id, expected_version, changes, metadata=metadata)
