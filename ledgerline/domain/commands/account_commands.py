"""Account commands. A command is a *request* to do something; it may be
rejected. Contrast with an event, which is an immutable fact that already
happened.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from decimal import Decimal

from ledgerline.domain.value_objects import Currency


@dataclass(frozen=True, kw_only=True)
class OpenAccount:
    owner_id: uuid.UUID
    currency: Currency
    customer_id: uuid.UUID | None = None
    account_type: str = "SAVINGS"
    nickname: str | None = None


@dataclass(frozen=True, kw_only=True)
class DepositMoney:
    account_id: uuid.UUID
    amount: Decimal
    source: str
    idempotency_key: str | None = None


@dataclass(frozen=True, kw_only=True)
class WithdrawMoney:
    account_id: uuid.UUID
    amount: Decimal
    destination: str
    idempotency_key: str | None = None


@dataclass(frozen=True, kw_only=True)
class FreezeAccount:
    account_id: uuid.UUID
    reason: str


@dataclass(frozen=True, kw_only=True)
class UnfreezeAccount:
    account_id: uuid.UUID
