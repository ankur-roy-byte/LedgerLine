"""Customer repository — load via replay, save via append (mirrors AccountRepository)."""
from __future__ import annotations

import uuid
from typing import Callable

from ledgerline.application.ports.event_store import EventMetadata, IEventStore
from ledgerline.domain.aggregates import Customer
from ledgerline.domain.exceptions import AggregateNotFoundError

AGGREGATE_TYPE = "Customer"

MetadataProvider = Callable[[], EventMetadata]


class CustomerRepository:
    def __init__(
        self,
        event_store: IEventStore,
        *,
        metadata_provider: MetadataProvider | None = None,
    ) -> None:
        self._store = event_store
        self._metadata_provider = metadata_provider

    def load(self, customer_id: uuid.UUID) -> Customer:
        customer = self.get_if_exists(customer_id)
        if customer is None:
            raise AggregateNotFoundError(f"Customer {customer_id} does not exist")
        return customer

    def get_if_exists(self, customer_id: uuid.UUID) -> Customer | None:
        stored = self._store.load_stream(customer_id)
        if not stored:
            return None
        customer = Customer(customer_id)
        for se in stored:
            customer.apply(se.event)
        return customer

    def save(self, customer: Customer, *, metadata: EventMetadata | None = None) -> None:
        changes = customer.pull_changes()
        if not changes:
            return
        expected_version = customer.version - len(changes)
        if metadata is None and self._metadata_provider is not None:
            metadata = self._metadata_provider()
        self._store.append(AGGREGATE_TYPE, customer.id, expected_version, changes, metadata=metadata)
