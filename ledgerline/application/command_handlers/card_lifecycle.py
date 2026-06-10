"""Card lifecycle command handlers."""
from __future__ import annotations

import uuid

from ledgerline.application.unit_of_work import IUnitOfWork
from ledgerline.domain.aggregates import Card
from ledgerline.domain.commands.card_commands import (
    ActivateCard,
    CancelCard,
    IssueCard,
    LockCard,
    UnlockCard,
)


class IssueCardHandler:
    def __call__(self, command: IssueCard, uow: IUnitOfWork) -> uuid.UUID:
        card_id = uuid.uuid4()
        card = Card(card_id)
        card.issue(
            account_id=command.account_id,
            last_four=command.last_four,
            expires_at=command.expires_at,
        )
        uow.cards.save(card)
        return card_id


class ActivateCardHandler:
    def __call__(self, command: ActivateCard, uow: IUnitOfWork) -> None:
        card = uow.cards.load(command.card_id)
        card.activate()
        uow.cards.save(card)


class LockCardHandler:
    def __call__(self, command: LockCard, uow: IUnitOfWork) -> None:
        card = uow.cards.load(command.card_id)
        card.lock(command.reason)
        uow.cards.save(card)


class UnlockCardHandler:
    def __call__(self, command: UnlockCard, uow: IUnitOfWork) -> None:
        card = uow.cards.load(command.card_id)
        card.unlock()
        uow.cards.save(card)


class CancelCardHandler:
    def __call__(self, command: CancelCard, uow: IUnitOfWork) -> None:
        card = uow.cards.load(command.card_id)
        card.cancel()
        uow.cards.save(card)
