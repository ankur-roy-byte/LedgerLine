from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from ledgerline.infrastructure.db.models import AccountBalanceModel


@dataclass(frozen=True)
class GetBalance:
    account_id: uuid.UUID


@dataclass(frozen=True)
class AccountBalanceDTO:
    account_id: uuid.UUID
    owner_id: uuid.UUID
    currency: str
    balance: Decimal
    is_frozen: bool
    updated_at: datetime


class GetBalanceHandler:
    """Reads the ``account_balances`` projection — never replays events."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def __call__(self, query: GetBalance) -> AccountBalanceDTO | None:
        row = self._session.get(AccountBalanceModel, query.account_id)
        if row is None:
            return None
        return AccountBalanceDTO(
            account_id=row.account_id,
            owner_id=row.owner_id,
            currency=row.currency,
            balance=row.balance,
            is_frozen=row.is_frozen,
            updated_at=row.updated_at,
        )
