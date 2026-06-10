from __future__ import annotations

from ledgerline.application.unit_of_work import IUnitOfWork
from ledgerline.domain.commands import WithdrawMoney


class WithdrawMoneyHandler:
    def __call__(self, command: WithdrawMoney, uow: IUnitOfWork) -> None:
        account = uow.accounts.load(command.account_id)
        account.withdraw(command.amount, destination=command.destination)
        uow.accounts.save(account)
