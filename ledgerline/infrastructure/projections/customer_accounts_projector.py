"""Builds the ``customer_accounts`` read model: which accounts a customer holds.

Only reacts to ``AccountOpened`` (and only when it carries a ``customer_id``).
Idempotent on the (customer_id, account_id) primary key.
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from ledgerline.application.ports.event_store import StoredEvent
from ledgerline.domain.events import AccountOpened
from ledgerline.infrastructure.db.models import CustomerAccountModel


class CustomerAccountsProjector:
    name = "customer_accounts"
    handles = {"AccountOpened"}

    def apply(self, session: Session, se: StoredEvent) -> None:
        event = se.event
        if not isinstance(event, AccountOpened) or event.customer_id is None:
            return
        if session.get(CustomerAccountModel, (event.customer_id, event.aggregate_id)) is not None:
            return  # idempotent
        session.add(
            CustomerAccountModel(
                customer_id=event.customer_id,
                account_id=event.aggregate_id,
                currency=event.currency.value,
                account_type=event.account_type,
                nickname=event.nickname,
                opened_at=event.occurred_at,
            )
        )
