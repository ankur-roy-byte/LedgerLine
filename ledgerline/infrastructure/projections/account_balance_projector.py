"""Builds the ``account_balances`` read model.

Idempotent via ``last_event_seq``: an event whose global sequence is not strictly
greater than what the row already absorbed is skipped, so redelivery or a rebuild
never double-counts.
"""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy.orm import Session

from ledgerline.application.ports.event_store import StoredEvent
from ledgerline.domain.events import (
    AccountFrozen,
    AccountOpened,
    AccountUnfrozen,
    MoneyDeposited,
    MoneyWithdrawn,
    TransferCredited,
    TransferDebited,
)
from ledgerline.infrastructure.db.models import AccountBalanceModel
from ledgerline.logging import get_logger

log = get_logger("projector.balance")


class AccountBalanceProjector:
    name = "account_balances"
    handles = {
        "AccountOpened",
        "MoneyDeposited",
        "MoneyWithdrawn",
        "TransferDebited",
        "TransferCredited",
        "AccountFrozen",
        "AccountUnfrozen",
    }

    def apply(self, session: Session, se: StoredEvent) -> None:
        event = se.event
        seq = se.global_seq

        if isinstance(event, AccountOpened):
            row = session.get(AccountBalanceModel, event.aggregate_id)
            if row is None:
                session.add(
                    AccountBalanceModel(
                        account_id=event.aggregate_id,
                        owner_id=event.owner_id,
                        customer_id=event.customer_id,
                        currency=event.currency.value,
                        balance=Decimal("0"),
                        is_frozen=False,
                        account_type=event.account_type,
                        nickname=event.nickname,
                        last_event_seq=seq,
                        updated_at=datetime.now(timezone.utc),
                    )
                )
            return

        row = session.get(AccountBalanceModel, event.aggregate_id)
        if row is None:
            log.warning("balance_row_missing", account_id=str(event.aggregate_id), seq=seq)
            return
        if row.last_event_seq >= seq:
            return  # already applied — idempotent

        if isinstance(event, (MoneyDeposited, TransferCredited)):
            row.balance = row.balance + event.amount
        elif isinstance(event, (MoneyWithdrawn, TransferDebited)):
            row.balance = row.balance - event.amount
        elif isinstance(event, AccountFrozen):
            row.is_frozen = True
        elif isinstance(event, AccountUnfrozen):
            row.is_frozen = False

        row.last_event_seq = seq
        row.updated_at = datetime.now(timezone.utc)
