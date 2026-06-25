"""The StandingOrder aggregate — a recurring transfer instruction.

Holds the schedule (a cron string) and lifecycle, but does NOT parse cron or know
"now": the scheduler-facing handler computes the next run time and decides when to
execute. Each execution just dispatches an ``InitiateTransfer`` — all the transfer
machinery is reused.

    ACTIVE ⇄ PAUSED      (terminal: CANCELLED, COMPLETED)
"""
from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Iterable

from ledgerline.domain.events import Event
from ledgerline.domain.events.standing_order_events import (
    StandingOrderCancelled,
    StandingOrderCompleted,
    StandingOrderCreated,
    StandingOrderExecuted,
    StandingOrderExecutionFailed,
    StandingOrderPaused,
    StandingOrderResumed,
)
from ledgerline.domain.exceptions import DomainError, InvalidStandingOrderStateError
from ledgerline.domain.value_objects import Currency

SO_ACTIVE = "ACTIVE"
SO_PAUSED = "PAUSED"
SO_CANCELLED = "CANCELLED"
SO_COMPLETED = "COMPLETED"


class StandingOrder:
    def __init__(self, standing_order_id: uuid.UUID) -> None:
        self.id = standing_order_id
        self.from_account_id: uuid.UUID | None = None
        self.to_account_id: uuid.UUID | None = None
        self.amount: Decimal | None = None
        self.currency: Currency | None = None
        self.cron: str | None = None
        self.end_date: datetime | None = None
        self.max_occurrences: int | None = None
        self.occurrences: int = 0
        self.status: str = SO_ACTIVE
        self.version: int = 0
        self.changes: list[Event] = []

    @classmethod
    def load(cls, so_id: uuid.UUID, events: Iterable[Event]) -> "StandingOrder":
        so = cls(so_id)
        for event in events:
            so.apply(event)
        return so

    def apply(self, event: Event) -> None:
        match event:
            case StandingOrderCreated():
                self.from_account_id = event.from_account_id
                self.to_account_id = event.to_account_id
                self.amount = event.amount
                self.currency = event.currency
                self.cron = event.cron
                self.end_date = event.end_date
                self.max_occurrences = event.max_occurrences
                self.status = SO_ACTIVE
            case StandingOrderPaused():
                self.status = SO_PAUSED
            case StandingOrderResumed():
                self.status = SO_ACTIVE
            case StandingOrderCancelled():
                self.status = SO_CANCELLED
            case StandingOrderCompleted():
                self.status = SO_COMPLETED
            case StandingOrderExecuted():
                self.occurrences += 1
            case StandingOrderExecutionFailed():
                pass  # failure does not consume an occurrence; order stays active
            case _:
                raise DomainError(f"StandingOrder cannot apply {type(event).__name__}")
        self.version += 1

    # --- commands ---
    def create(
        self,
        from_account_id: uuid.UUID,
        to_account_id: uuid.UUID,
        amount: Decimal,
        currency: Currency,
        cron: str,
        end_date: datetime | None = None,
        max_occurrences: int | None = None,
    ) -> None:
        if self.version != 0:
            raise InvalidStandingOrderStateError("Standing order already created")
        self._record(
            StandingOrderCreated(
                aggregate_id=self.id,
                standing_order_id=self.id,
                from_account_id=from_account_id,
                to_account_id=to_account_id,
                amount=amount,
                currency=currency,
                cron=cron,
                end_date=end_date,
                max_occurrences=max_occurrences,
            )
        )

    def pause(self) -> None:
        self._require_status(SO_ACTIVE, "pause")
        self._record(StandingOrderPaused(aggregate_id=self.id, standing_order_id=self.id))

    def resume(self) -> None:
        self._require_status(SO_PAUSED, "resume")
        self._record(StandingOrderResumed(aggregate_id=self.id, standing_order_id=self.id))

    def cancel(self) -> None:
        if self.status in (SO_CANCELLED, SO_COMPLETED):
            raise InvalidStandingOrderStateError(f"Cannot cancel a {self.status} order")
        self._record(StandingOrderCancelled(aggregate_id=self.id, standing_order_id=self.id))

    def complete(self) -> None:
        if self.status in (SO_CANCELLED, SO_COMPLETED):
            return
        self._record(StandingOrderCompleted(aggregate_id=self.id, standing_order_id=self.id))

    def record_execution(self, execution_id: uuid.UUID, transfer_id: uuid.UUID) -> None:
        self._require_status(SO_ACTIVE, "execute")
        self._record(
            StandingOrderExecuted(
                aggregate_id=self.id,
                standing_order_id=self.id,
                execution_id=execution_id,
                transfer_id=transfer_id,
            )
        )

    def record_failed_execution(self, execution_id: uuid.UUID, reason: str) -> None:
        self._record(
            StandingOrderExecutionFailed(
                aggregate_id=self.id,
                standing_order_id=self.id,
                execution_id=execution_id,
                reason=reason,
            )
        )

    # --- predicates / protocol ---
    @property
    def is_active(self) -> bool:
        return self.status == SO_ACTIVE

    def occurrences_exhausted(self) -> bool:
        return self.max_occurrences is not None and self.occurrences >= self.max_occurrences

    def past_end_date(self, now: datetime) -> bool:
        return self.end_date is not None and now > self.end_date

    def pull_changes(self) -> list[Event]:
        changes, self.changes = self.changes, []
        return changes

    # --- internals ---
    def _record(self, event: Event) -> None:
        self.apply(event)
        self.changes.append(event)

    def _require_status(self, expected: str, action: str) -> None:
        if self.status != expected:
            raise InvalidStandingOrderStateError(f"Cannot {action} a {self.status} order")
