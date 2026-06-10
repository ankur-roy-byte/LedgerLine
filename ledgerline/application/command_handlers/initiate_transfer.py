"""InitiateTransfer handler — step 1 of the saga (the synchronous part).

Loads both accounts, **locks the FX rate now** (so a replay is deterministic),
debits the source, and records the transfer's birth on two streams plus the saga
state:

* ``TransferDebited`` on the *source account* stream (money has left),
* ``TransferInitiated`` on the *transfer* stream (carries the locked rate),
* a ``transfer_saga`` row in status ``DEBITED``.

The asynchronous half (crediting the destination in its own currency, or
compensating) is the saga worker reacting to the published ``TransferDebited``.
"""
from __future__ import annotations

import uuid
from decimal import Decimal

from ledgerline.application.ports.fx_rate_provider import IFxRateProvider
from ledgerline.application.ports.saga_store import STATUS_DEBITED, TransferSagaState
from ledgerline.application.unit_of_work import IUnitOfWork
from ledgerline.domain.commands import InitiateTransfer
from ledgerline.domain.events import TransferInitiated
from ledgerline.domain.events.base import utcnow
from ledgerline.domain.value_objects import new_transfer_id

TRANSFER_AGGREGATE = "Transfer"


class InitiateTransferHandler:
    def __init__(self, fx_provider: IFxRateProvider) -> None:
        self._fx = fx_provider

    def __call__(self, command: InitiateTransfer, uow: IUnitOfWork) -> uuid.UUID:
        transfer_id = new_transfer_id()

        source = uow.accounts.load(command.from_account_id)
        target = uow.accounts.load(command.to_account_id)  # validates existence + currency
        source_ccy = source.currency  # type: ignore[union-attr]
        target_ccy = target.currency  # type: ignore[union-attr]

        fx_rate = (
            Decimal("1")
            if source_ccy == target_ccy
            else self._fx.get_rate(source_ccy, target_ccy, utcnow())
        )

        # 1) debit the source account (enforces funds + not-frozen invariants)
        source.debit_for_transfer(
            transfer_id=transfer_id,
            amount=command.amount,
            to_account_id=command.to_account_id,
        )
        uow.accounts.save(source)

        # 2) open the transfer lifecycle stream with the locked rate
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
                    currency=source_ccy,  # type: ignore[arg-type]
                    target_currency=target_ccy,
                    fx_rate=fx_rate,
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
                currency=source_ccy.value,  # type: ignore[union-attr]
                status=STATUS_DEBITED,
            )
        )
        return transfer_id
