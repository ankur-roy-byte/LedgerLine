"""Authorization/settlement command handlers — thin delegates to AuthSettleSaga."""
from __future__ import annotations

import uuid

from ledgerline.application.sagas.auth_settle_saga import AuthSettleSaga
from ledgerline.application.unit_of_work import IUnitOfWork
from ledgerline.domain.commands.card_commands import (
    ReleaseExpiredHold,
    RequestAuthorization,
    SettleAuthorization,
    VoidAuthorization,
)


class RequestAuthorizationHandler:
    def __init__(self, saga: AuthSettleSaga) -> None:
        self._saga = saga

    def __call__(self, command: RequestAuthorization, uow: IUnitOfWork) -> tuple[uuid.UUID, str]:
        return self._saga.authorize(
            uow, card_id=command.card_id, merchant=command.merchant, amount=command.amount
        )


class SettleAuthorizationHandler:
    def __init__(self, saga: AuthSettleSaga) -> None:
        self._saga = saga

    def __call__(self, command: SettleAuthorization, uow: IUnitOfWork) -> None:
        self._saga.settle(uow, auth_id=command.auth_id, settled_amount=command.settled_amount)


class VoidAuthorizationHandler:
    def __init__(self, saga: AuthSettleSaga) -> None:
        self._saga = saga

    def __call__(self, command: VoidAuthorization, uow: IUnitOfWork) -> None:
        self._saga.void(uow, auth_id=command.auth_id)


class ReleaseExpiredHoldHandler:
    def __init__(self, saga: AuthSettleSaga) -> None:
        self._saga = saga

    def __call__(self, command: ReleaseExpiredHold, uow: IUnitOfWork) -> None:
        self._saga.release_expired(uow, auth_id=command.auth_id)
