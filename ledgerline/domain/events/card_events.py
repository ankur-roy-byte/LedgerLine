"""Events for the Card aggregate and the authorization/settlement flow.

``aggregate_id`` is the card id. We never store a full PAN — only ``last_four`` —
to stay clear of PCI-DSS scope. The matching money movements (``FundsHeld``,
``FundsReleased``, ``MoneyWithdrawn``) live on the *account* stream.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from ledgerline.domain.events.base import Event


@dataclass(frozen=True, kw_only=True)
class CardIssued(Event):
    card_id: uuid.UUID
    account_id: uuid.UUID
    last_four: str
    expires_at: datetime


@dataclass(frozen=True, kw_only=True)
class CardActivated(Event):
    card_id: uuid.UUID


@dataclass(frozen=True, kw_only=True)
class CardLocked(Event):
    card_id: uuid.UUID
    reason: str


@dataclass(frozen=True, kw_only=True)
class CardUnlocked(Event):
    card_id: uuid.UUID


@dataclass(frozen=True, kw_only=True)
class CardCancelled(Event):
    card_id: uuid.UUID


# --- authorization lifecycle ---
@dataclass(frozen=True, kw_only=True)
class AuthorizationRequested(Event):
    card_id: uuid.UUID
    auth_id: uuid.UUID
    merchant: str
    amount: Decimal
    expires_at: datetime


@dataclass(frozen=True, kw_only=True)
class AuthorizationApproved(Event):
    card_id: uuid.UUID
    auth_id: uuid.UUID


@dataclass(frozen=True, kw_only=True)
class AuthorizationDeclined(Event):
    card_id: uuid.UUID
    auth_id: uuid.UUID
    reason: str


@dataclass(frozen=True, kw_only=True)
class AuthorizationSettled(Event):
    card_id: uuid.UUID
    auth_id: uuid.UUID
    settled_amount: Decimal


@dataclass(frozen=True, kw_only=True)
class AuthorizationVoided(Event):
    card_id: uuid.UUID
    auth_id: uuid.UUID
