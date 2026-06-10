from __future__ import annotations

from ledgerline.application.unit_of_work import IUnitOfWork
from ledgerline.domain.commands import FreezeAccount, UnfreezeAccount


class FreezeAccountHandler:
    def __call__(self, command: FreezeAccount, uow: IUnitOfWork) -> None:
        account = uow.accounts.load(command.account_id)
        account.freeze(reason=command.reason)
        uow.accounts.save(account)


class UnfreezeAccountHandler:
    def __call__(self, command: UnfreezeAccount, uow: IUnitOfWork) -> None:
        account = uow.accounts.load(command.account_id)
        account.unfreeze()
        uow.accounts.save(account)
