"""Builds the ``transaction_history`` read model (one row per money movement).

Idempotent via the unique ``event_id`` column: re-applying the same event is a
no-op because the row already exists.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ledgerline.application.ports.event_store import StoredEvent
from ledgerline.domain.events import (
    MoneyDeposited,
    MoneyWithdrawn,
    TransferCredited,
    TransferDebited,
)
from ledgerline.infrastructure.db.models import TransactionHistoryModel

_KINDS = {
    "MoneyDeposited": "deposit",
    "MoneyWithdrawn": "withdraw",
    "TransferDebited": "transfer_out",
    "TransferCredited": "transfer_in",
}


class TransactionHistoryProjector:
    name = "transaction_history"
    handles = set(_KINDS)

    def apply(self, session: Session, se: StoredEvent) -> None:
        event = se.event

        already = session.execute(
            select(TransactionHistoryModel.id).where(
                TransactionHistoryModel.event_id == event.event_id
            )
        ).first()
        if already is not None:
            return  # idempotent

        counterparty = None
        transfer_id = None
        if isinstance(event, (TransferDebited, TransferCredited)):
            counterparty = event.counterparty_id
            transfer_id = event.transfer_id

        session.add(
            TransactionHistoryModel(
                account_id=event.aggregate_id,
                kind=_KINDS[se.event_type],
                amount=event.amount,
                counterparty=counterparty,
                transfer_id=transfer_id,
                occurred_at=event.occurred_at,
                event_id=event.event_id,
            )
        )
