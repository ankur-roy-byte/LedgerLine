"""``IAccountRepository`` port.

A repository hides the event-sourcing mechanics: callers think they are loading
and saving an ``Account``, but underneath it replays an event stream to load and
appends new events to save (with optimistic concurrency).
"""
from __future__ import annotations

import uuid
from typing import Protocol

from ledgerline.domain.aggregates import Account


class IAccountRepository(Protocol):
    def load(self, account_id: uuid.UUID) -> Account:
        """Reconstitute from snapshot + subsequent events. Raises
        ``AggregateNotFoundError`` if the stream does not exist."""
        ...

    def get_if_exists(self, account_id: uuid.UUID) -> Account | None:
        ...

    def save(self, account: Account) -> None:
        """Append the aggregate's pulled changes with optimistic concurrency."""
        ...
