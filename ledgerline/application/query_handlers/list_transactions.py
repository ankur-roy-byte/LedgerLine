from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ledgerline.infrastructure.db.models import TransactionHistoryModel


@dataclass(frozen=True)
class ListTransactions:
    account_id: uuid.UUID
    from_ts: datetime | None = None
    to_ts: datetime | None = None
    kind: str | None = None
    limit: int = 50


@dataclass(frozen=True)
class TransactionDTO:
    id: int
    account_id: uuid.UUID
    kind: str
    amount: Decimal
    counterparty: uuid.UUID | None
    transfer_id: uuid.UUID | None
    occurred_at: datetime


class ListTransactionsHandler:
    def __init__(self, session: Session) -> None:
        self._session = session

    def __call__(self, query: ListTransactions) -> list[TransactionDTO]:
        stmt = select(TransactionHistoryModel).where(
            TransactionHistoryModel.account_id == query.account_id
        )
        if query.from_ts is not None:
            stmt = stmt.where(TransactionHistoryModel.occurred_at >= query.from_ts)
        if query.to_ts is not None:
            stmt = stmt.where(TransactionHistoryModel.occurred_at <= query.to_ts)
        if query.kind is not None:
            stmt = stmt.where(TransactionHistoryModel.kind == query.kind)
        stmt = stmt.order_by(TransactionHistoryModel.occurred_at.desc()).limit(
            min(query.limit, 500)
        )
        rows = self._session.execute(stmt).scalars().all()
        return [
            TransactionDTO(
                id=r.id,
                account_id=r.account_id,
                kind=r.kind,
                amount=r.amount,
                counterparty=r.counterparty,
                transfer_id=r.transfer_id,
                occurred_at=r.occurred_at,
            )
            for r in rows
        ]
