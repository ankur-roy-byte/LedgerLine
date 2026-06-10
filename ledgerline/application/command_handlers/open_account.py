from __future__ import annotations

import uuid

from ledgerline.application.unit_of_work import IUnitOfWork
from ledgerline.domain.aggregates import Account
from ledgerline.domain.commands import OpenAccount
from ledgerline.domain.exceptions import CustomerNotVerifiedError
from ledgerline.domain.value_objects import new_account_id


class OpenAccountHandler:
    def __call__(self, command: OpenAccount, uow: IUnitOfWork) -> uuid.UUID:
        # Cross-aggregate invariant, enforced at command time (not in the
        # aggregate): an account linked to a Customer requires that Customer to
        # be KYC-verified. We do NOT embed Customer state in Account — the check
        # happens here; existing accounts persist by design even if the customer
        # later changes state.
        if command.customer_id is not None:
            customer = uow.customers.load(command.customer_id)
            if not customer.is_kyc_verified:
                raise CustomerNotVerifiedError(
                    f"Customer {command.customer_id} is not KYC-verified"
                )

        account_id = new_account_id()
        account = Account(account_id)
        account.open(
            owner_id=command.owner_id,
            currency=command.currency,
            customer_id=command.customer_id,
            account_type=command.account_type,
            nickname=command.nickname,
        )
        uow.accounts.save(account)
        return account_id
