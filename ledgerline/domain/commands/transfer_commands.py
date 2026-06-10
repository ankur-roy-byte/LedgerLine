"""Transfer commands.

``InitiateTransfer`` is the only command a client issues. The follow-up steps
(``CreditForTransfer``, ``RefundForTransfer``) are internal commands the saga
issues to itself as it reacts to events — they are not part of the public API.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True, kw_only=True)
class InitiateTransfer:
    from_account_id: uuid.UUID
    to_account_id: uuid.UUID
    amount: Decimal
    idempotency_key: str | None = None


@dataclass(frozen=True, kw_only=True)
class CreditForTransfer:
    transfer_id: uuid.UUID
    to_account_id: uuid.UUID
    from_account_id: uuid.UUID
    amount: Decimal
    currency: str


@dataclass(frozen=True, kw_only=True)
class RefundForTransfer:
    transfer_id: uuid.UUID
    from_account_id: uuid.UUID
    to_account_id: uuid.UUID
    amount: Decimal
    reason: str
