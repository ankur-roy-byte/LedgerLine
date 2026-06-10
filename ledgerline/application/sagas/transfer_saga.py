"""Transfer saga — the asynchronous half of a transfer.

Reacts to ``TransferDebited`` (published after the source was debited) and tries
to credit the destination:

    INITIATED → DEBITED → CREDITING → COMPLETED
                                  ↘ (credit rejected) → COMPENSATING → FAILED

Cross-currency: the rate was locked at initiation and lives on the
``TransferInitiated`` event. The saga reads it back (deterministic on replay),
converts the source amount, records a ``TransferConverted`` audit event, and
credits the destination in *its own* currency. Compensation always refunds the
exact source amount in the source currency — the customer never eats FX drift
caused by the bank's internal failure.

No two-phase commit: every step is a local transaction on a single aggregate,
made safe by compensation and idempotency (each consumed event id is recorded;
``ConcurrencyError`` is re-raised so the worker retries rather than compensating).
"""
from __future__ import annotations

from decimal import ROUND_HALF_EVEN, Decimal

from ledgerline.application.ports.saga_store import STATUS_COMPLETED, STATUS_FAILED
from ledgerline.application.unit_of_work import IUnitOfWork
from ledgerline.domain.events import (
    TransferCompleted,
    TransferConverted,
    TransferDebited,
    TransferFailed,
    TransferInitiated,
)
from ledgerline.domain.exceptions import ConcurrencyError, DomainError
from ledgerline.logging import get_logger

TRANSFER_AGGREGATE = "Transfer"
_CENTS = Decimal("0.0001")
log = get_logger("saga.transfer")


class TransferSaga:
    def on_transfer_debited(self, event: TransferDebited, uow: IUnitOfWork) -> None:
        transfer_id = event.transfer_id
        saga = uow.sagas.get(transfer_id)
        if saga is None:
            log.warning("saga_missing_state", transfer_id=str(transfer_id))
            return
        if saga.status in (STATUS_COMPLETED, STATUS_FAILED):
            return  # terminal — nothing to do
        if saga.already_processed(event.event_id):
            return  # duplicate delivery

        initiated = self._initiated(uow, transfer_id)
        target_ccy = (
            initiated.target_currency
            if initiated and initiated.target_currency is not None
            else event.currency
        )
        fx_rate = initiated.fx_rate if initiated else Decimal("1")
        cross_currency = target_ccy != event.currency
        target_amount = (
            (event.amount * fx_rate).quantize(_CENTS, rounding=ROUND_HALF_EVEN)
            if cross_currency
            else event.amount
        )

        try:
            self._credit_destination(event, uow, amount=target_amount)
            lifecycle: list = []
            if cross_currency:
                lifecycle.append(
                    TransferConverted(
                        aggregate_id=transfer_id,
                        transfer_id=transfer_id,
                        source_amount=event.amount,
                        target_amount=target_amount,
                        fx_rate=fx_rate,
                        source_currency=event.currency,
                        target_currency=target_ccy,
                    )
                )
            lifecycle.append(TransferCompleted(aggregate_id=transfer_id, transfer_id=transfer_id))
            uow.events.append(TRANSFER_AGGREGATE, transfer_id, 1, lifecycle)
            saga.status = STATUS_COMPLETED
            log.info("transfer_completed", transfer_id=str(transfer_id), cross_currency=cross_currency)
        except ConcurrencyError:
            raise  # let the worker retry; do NOT compensate
        except DomainError as exc:
            self._compensate(event, uow, reason=str(exc))
            uow.events.append(
                TRANSFER_AGGREGATE,
                transfer_id,
                1,
                [TransferFailed(aggregate_id=transfer_id, transfer_id=transfer_id, reason=str(exc))],
            )
            saga.status = STATUS_FAILED
            saga.reason = str(exc)
            log.info("transfer_failed", transfer_id=str(transfer_id), reason=str(exc))

        saga.mark_processed(event.event_id)
        uow.sagas.update(saga)

    # ------------------------------------------------------------------ #
    def _initiated(self, uow: IUnitOfWork, transfer_id) -> TransferInitiated | None:
        for se in uow.events.load_stream(transfer_id):
            if isinstance(se.event, TransferInitiated):
                return se.event
        return None

    def _credit_destination(self, event: TransferDebited, uow: IUnitOfWork, *, amount) -> None:
        dest = uow.accounts.load(event.counterparty_id)
        dest.credit_for_transfer(
            transfer_id=event.transfer_id,
            amount=amount,
            from_account_id=event.aggregate_id,
            currency=dest.currency,  # credit in the destination's own currency
        )
        uow.accounts.save(dest)

    def _compensate(self, event: TransferDebited, uow: IUnitOfWork, *, reason: str) -> None:
        source = uow.accounts.load(event.aggregate_id)
        source.refund_for_transfer(
            transfer_id=event.transfer_id,
            amount=event.amount,  # exact source amount, source currency
            to_account_id=event.counterparty_id,
        )
        uow.accounts.save(source)
