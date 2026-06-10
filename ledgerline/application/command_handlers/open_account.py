from __future__ import annotations

import uuid

from ledgerline.application.unit_of_work import IUnitOfWork
from ledgerline.domain.aggregates import Account
from ledgerline.domain.commands import OpenAccount
from ledgerline.domain.value_objects import new_account_id


class OpenAccountHandler:
    def __call__(self, command: OpenAccount, uow: IUnitOfWork) -> uuid.UUID:
        account_id = new_account_id()
        account = Account(account_id)
        account.open(owner_id=command.owner_id, currency=command.currency)
        uow.accounts.save(account)
        return account_id
