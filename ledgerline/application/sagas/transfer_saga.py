"""Transfer saga — the asynchronous half of a transfer.

It reacts to ``TransferDebited`` (published after the source account was
debited) and tries to credit the destination:

    INITIATED → DEBITED → CREDITING → COMPLETED
                                  ↘ (credit rejected) → COMPENSATING → FAILED

If the destination cannot be credited (frozen, currency mismatch, missing), the
saga compensates by refunding the source and marks the transfer ``FAILED``. No
two-phase commit: every step is a local transaction on a single aggregate, made
safe by compensation and idempotency.

Idempotency: each consumed event id is recorded on the saga state, and the
status machine refuses to act twice — so at-least-once redelivery is harmless.
``ConcurrencyError`` is deliberately *not* treated as a business failure: it is
re-raised so the worker retries rather than wrongly compensating.
"""
from __future__ import annotations

from ledgerline.application.ports.saga_store import (
    STATUS_COMPLETED,
    STATUS_FAILED,
)
from ledgerline.application.unit_of_work import IUnitOfWork
from ledgerline.domain.events import (
    TransferCompleted,
    TransferDebited,
    TransferFailed,
)
from ledgerline.domain.exceptions import ConcurrencyError, DomainError
from ledgerline.logging import get_logger

TRANSFER_AGGREGATE = "Transfer"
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

        try:
            self._credit_destination(event, uow)
            uow.events.append(
                TRANSFER_AGGREGATE,
                transfer_id,
                1,  # after TransferInitiated (v1)
                [TransferCompleted(aggregate_id=transfer_id, transfer_id=transfer_id)],
            )
            saga.status = STATUS_COMPLETED
            log.info("transfer_completed", transfer_id=str(transfer_id))
        except ConcurrencyError:
            raise  # let the worker retry; do NOT compensate
        except DomainError as exc:
            self._compensate(event, uow, reason=str(exc))
            uow.events.append(
                TRANSFER_AGGREGATE,
                transfer_id,
                1,
                [
                    TransferFailed(
                        aggregate_id=transfer_id, transfer_id=transfer_id, reason=str(exc)
                    )
                ],
            )
            saga.status = STATUS_FAILED
            saga.reason = str(exc)
            log.info("transfer_failed", transfer_id=str(transfer_id), reason=str(exc))

        saga.mark_processed(event.event_id)
        uow.sagas.update(saga)

    # ------------------------------------------------------------------ #
    def _credit_destination(self, event: TransferDebited, uow: IUnitOfWork) -> None:
        dest = uow.accounts.load(event.counterparty_id)
        dest.credit_for_transfer(
            transfer_id=event.transfer_id,
            amount=event.amount,
            from_account_id=event.aggregate_id,
            currency=event.currency,
        )
        uow.accounts.save(dest)

    def _compensate(self, event: TransferDebited, uow: IUnitOfWork, *, reason: str) -> None:
        source = uow.accounts.load(event.aggregate_id)
        source.refund_for_transfer(
            transfer_id=event.transfer_id,
            amount=event.amount,
            to_account_id=event.counterparty_id,
        )
        uow.accounts.save(source)
