"""Events emitted by the Account aggregate.

``aggregate_id`` is the account id. Amounts are stored as ``Decimal`` plus the
``Currency`` so each event is fully self-describing when replayed years later —
you never need another table to interpret an event.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from ledgerline.domain.events.base import Event
from ledgerline.domain.value_objects import Currency


@dataclass(frozen=True, kw_only=True)
class AccountOpened(Event):
    owner_id: uuid.UUID
    currency: Currency
    # Links the account to a KYC-verified Customer aggregate (optional for
    # standalone accounts; required by the customer-scoped open endpoint).
    customer_id: uuid.UUID | None = None
    account_type: str = "SAVINGS"  # SAVINGS | CURRENT | FIXED_DEPOSIT
    nickname: str | None = None


@dataclass(frozen=True, kw_only=True)
class MoneyDeposited(Event):
    amount: Decimal
    currency: Currency
    source: str


@dataclass(frozen=True, kw_only=True)
class MoneyWithdrawn(Event):
    amount: Decimal
    currency: Currency
    destination: str


@dataclass(frozen=True, kw_only=True)
class FundsHeld(Event):
    auth_id: uuid.UUID
    amount: Decimal
    currency: Currency
    expires_at: datetime


@dataclass(frozen=True, kw_only=True)
class FundsReleased(Event):
    auth_id: uuid.UUID
    reason: str


@dataclass(frozen=True, kw_only=True)
class AccountFrozen(Event):
    reason: str


@dataclass(frozen=True, kw_only=True)
class AccountUnfrozen(Event):
    pass
