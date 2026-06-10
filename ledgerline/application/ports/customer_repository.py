"""``ICustomerRepository`` port — load/save the Customer aggregate via events."""
from __future__ import annotations

import uuid
from typing import Protocol

from ledgerline.domain.aggregates import Customer


class ICustomerRepository(Protocol):
    def load(self, customer_id: uuid.UUID) -> Customer:
        """Reconstitute from the event stream. Raises ``AggregateNotFoundError``."""
        ...

    def get_if_exists(self, customer_id: uuid.UUID) -> Customer | None:
        ...

    def save(self, customer: Customer) -> None:
        ...
