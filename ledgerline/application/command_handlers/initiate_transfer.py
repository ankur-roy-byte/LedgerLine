"""InitiateTransfer handler — step 1 of the saga (the synchronous part).

Loads the source account, debits it, and records the transfer's birth on two
streams plus the saga state:

* ``TransferDebited`` on the *source account* stream (money has left),
* ``TransferInitiated`` on the *transfer* stream (audit/lifecycle),
* a ``transfer_saga`` row in status ``INITIATED``.

The asynchronous half (crediting the destination, or compensating) is the saga
worker reacting to the published ``TransferDebited`` — see
``application/sagas/transfer_saga.py``.
"""
from __future__ import annotations

import uuid

from ledgerline.application.ports.saga_store import (
    STATUS_DEBITED,
    TransferSagaState,
)
from ledgerline.application.unit_of_work import IUnitOfWork
from ledgerline.domain.commands import InitiateTransfer
from ledgerline.domain.events import TransferInitiated
from ledgerline.domain.value_objects import new_transfer_id

TRANSFER_AGGREGATE = "Transfer"


class InitiateTransferHandler:
    def __call__(self, command: InitiateTransfer, uow: IUnitOfWork) -> uuid.UUID:
        transfer_id = new_transfer_id()

        # 1) debit the source account (enforces funds + not-frozen invariants)
        source = uow.accounts.load(command.from_account_id)
        source.debit_for_transfer(
            transfer_id=transfer_id,
            amount=command.amount,
            to_account_id=command.to_account_id,
        )
        currency = source.currency.value  # type: ignore[union-attr]
        uow.accounts.save(source)

        # 2) open the transfer lifecycle stream
        uow.events.append(
            TRANSFER_AGGREGATE,
            transfer_id,
            0,
            [
                TransferInitiated(
                    aggregate_id=transfer_id,
                    transfer_id=transfer_id,
                    from_account_id=command.from_account_id,
                    to_account_id=command.to_account_id,
                    amount=command.amount,
                    currency=source.currency,  # type: ignore[arg-type]
                )
            ],
        )

        # 3) persist saga state (already past the debit step)
        uow.sagas.create(
            TransferSagaState(
                transfer_id=transfer_id,
                from_account_id=command.from_account_id,
                to_account_id=command.to_account_id,
                amount=command.amount,
                currency=currency,
                status=STATUS_DEBITED,
            )
        )
        return transfer_id
