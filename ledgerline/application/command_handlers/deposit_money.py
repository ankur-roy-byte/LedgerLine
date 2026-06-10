from __future__ import annotations

from ledgerline.application.unit_of_work import IUnitOfWork
from ledgerline.domain.commands import DepositMoney


class DepositMoneyHandler:
    def __call__(self, command: DepositMoney, uow: IUnitOfWork) -> None:
        account = uow.accounts.load(command.account_id)
        account.deposit(command.amount, source=command.source)
        uow.accounts.save(account)
