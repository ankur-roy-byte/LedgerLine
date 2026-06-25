"""Standing-order commands."""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from ledgerline.domain.value_objects import Currency


@dataclass(frozen=True, kw_only=True)
class CreateStandingOrder:
    from_account_id: uuid.UUID
    to_account_id: uuid.UUID
    amount: Decimal
    currency: Currency
    cron: str
    end_date: datetime | None = None
    max_occurrences: int | None = None


@dataclass(frozen=True, kw_only=True)
class PauseStandingOrder:
    standing_order_id: uuid.UUID


@dataclass(frozen=True, kw_only=True)
class ResumeStandingOrder:
    standing_order_id: uuid.UUID


@dataclass(frozen=True, kw_only=True)
class CancelStandingOrder:
    standing_order_id: uuid.UUID


@dataclass(frozen=True, kw_only=True)
class ExecuteStandingOrder:
    standing_order_id: uuid.UUID
