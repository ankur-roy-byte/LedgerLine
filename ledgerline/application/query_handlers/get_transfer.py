from __future__ import annotations

import uuid
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy.orm import Session

from ledgerline.infrastructure.db.models import TransferSagaModel


@dataclass(frozen=True)
class GetTransferStatus:
    transfer_id: uuid.UUID


@dataclass(frozen=True)
class TransferStatusDTO:
    transfer_id: uuid.UUID
    from_account_id: uuid.UUID
    to_account_id: uuid.UUID
    amount: Decimal
    currency: str
    status: str
    reason: str | None


class GetTransferStatusHandler:
    def __init__(self, session: Session) -> None:
        self._session = session

    def __call__(self, query: GetTransferStatus) -> TransferStatusDTO | None:
        row = self._session.get(TransferSagaModel, query.transfer_id)
        if row is None:
            return None
        return TransferStatusDTO(
            transfer_id=row.transfer_id,
            from_account_id=row.from_account_id,
            to_account_id=row.to_account_id,
            amount=row.amount,
            currency=row.currency,
            status=row.status,
            reason=row.reason,
        )
