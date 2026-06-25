"""Events for the StandingOrder aggregate (recurring transfers).

The schedule is a cron string stored on the creation event; cron parsing is done
outside the aggregate (in the scheduler-facing handler) so the domain stays free
of third-party libraries.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from ledgerline.domain.events.base import Event
from ledgerline.domain.value_objects import Currency


@dataclass(frozen=True, kw_only=True)
class StandingOrderCreated(Event):
    standing_order_id: uuid.UUID
    from_account_id: uuid.UUID
    to_account_id: uuid.UUID
    amount: Decimal
    currency: Currency
    cron: str
    end_date: datetime | None = None
    max_occurrences: int | None = None


@dataclass(frozen=True, kw_only=True)
class StandingOrderPaused(Event):
    standing_order_id: uuid.UUID


@dataclass(frozen=True, kw_only=True)
class StandingOrderResumed(Event):
    standing_order_id: uuid.UUID


@dataclass(frozen=True, kw_only=True)
class StandingOrderCancelled(Event):
    standing_order_id: uuid.UUID


@dataclass(frozen=True, kw_only=True)
class StandingOrderCompleted(Event):
    standing_order_id: uuid.UUID


@dataclass(frozen=True, kw_only=True)
class StandingOrderExecuted(Event):
    standing_order_id: uuid.UUID
    execution_id: uuid.UUID
    transfer_id: uuid.UUID


@dataclass(frozen=True, kw_only=True)
class StandingOrderExecutionFailed(Event):
    standing_order_id: uuid.UUID
    execution_id: uuid.UUID
    reason: str
