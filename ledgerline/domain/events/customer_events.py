"""Events emitted by the Customer aggregate.

``aggregate_id`` is the customer id. KYC lifecycle events live here too (added in
the KYC milestone) so a customer's whole identity history is one stream.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass

from ledgerline.domain.events.base import Event


@dataclass(frozen=True, kw_only=True)
class CustomerRegistered(Event):
    customer_id: uuid.UUID
    email: str
    full_name: str


@dataclass(frozen=True, kw_only=True)
class EmailUpdated(Event):
    customer_id: uuid.UUID
    email: str


@dataclass(frozen=True, kw_only=True)
class PhoneAdded(Event):
    customer_id: uuid.UUID
    phone: str


@dataclass(frozen=True, kw_only=True)
class AddressUpdated(Event):
    customer_id: uuid.UUID
    address: str
