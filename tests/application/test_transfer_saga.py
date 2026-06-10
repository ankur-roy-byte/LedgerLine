"""Transfer saga tests — the headline distributed-transaction scenario.

A transfers ₹500 to B:
  * happy path: both balances reflect it, transfer COMPLETED;
  * B frozen: A is refunded and the transfer is marked FAILED (compensation);
  * redelivery: re-running the same debit event is a no-op (idempotent).
"""
from __future__ import annotations

import uuid
from decimal import Decimal

import pytest

from ledgerline.application.ports.saga_store import (
    STATUS_COMPLETED,
    STATUS_DEBITED,
    STATUS_FAILED,
)
from ledgerline.application.sagas.transfer_saga import TransferSaga
from ledgerline.domain.commands import (
    DepositMoney,
    FreezeAccount,
    InitiateTransfer,
    OpenAccount,
)
from ledgerline.domain.exceptions import InsufficientFundsError
from ledgerline.domain.value_objects import Currency
from ledgerline.infrastructure.repositories.account_repository import AccountRepository


def _two_accounts(world, *, fund_a="1000"):
    bus = world.command_bus()
    a = bus.dispatch(OpenAccount(owner_id=uuid.uuid4(), currency=Currency.INR))
    b = bus.dispatch(OpenAccount(owner_id=uuid.uuid4(), currency=Currency.INR))
    bus.dispatch(DepositMoney(account_id=a, amount=Decimal(fund_a), source="x"))
    return bus, a, b


def _debited_event(world):
    return next(
        se.event for se in world.store.read_all() if se.event_type == "TransferDebited"
    )


def _run_saga(world):
    saga = TransferSaga()
    uow = world.unit_of_work()
    with uow:
        saga.on_transfer_debited(_debited_event(world), uow)
        uow.commit()


def test_successful_transfer_moves_money(world):
    bus, a, b = _two_accounts(world)
    transfer_id = bus.dispatch(
        InitiateTransfer(from_account_id=a, to_account_id=b, amount=Decimal("500"))
    )
    repo = AccountRepository(world.store)

    # synchronous half: source debited, saga awaiting credit
    assert repo.load(a).balance.amount == Decimal("500.0000")
    assert world.sagas.get(transfer_id).status == STATUS_DEBITED

    _run_saga(world)

    assert repo.load(b).balance.amount == Decimal("500.0000")
    assert world.sagas.get(transfer_id).status == STATUS_COMPLETED


def test_transfer_to_frozen_account_is_compensated(world):
    bus, a, b = _two_accounts(world)
    bus.dispatch(FreezeAccount(account_id=b, reason="hold"))
    transfer_id = bus.dispatch(
        InitiateTransfer(from_account_id=a, to_account_id=b, amount=Decimal("500"))
    )
    repo = AccountRepository(world.store)

    _run_saga(world)

    # A refunded back to full, B untouched, transfer FAILED
    assert repo.load(a).balance.amount == Decimal("1000.0000")
    assert repo.load(b).balance.amount == Decimal("0.0000")
    saga = world.sagas.get(transfer_id)
    assert saga.status == STATUS_FAILED
    assert saga.reason


def test_initiate_transfer_insufficient_funds_rejected(world):
    bus, a, b = _two_accounts(world, fund_a="100")
    with pytest.raises(InsufficientFundsError):
        bus.dispatch(InitiateTransfer(from_account_id=a, to_account_id=b, amount=Decimal("500")))
    # no transfer events emitted
    assert not world.bus.events_of_type("TransferDebited")


def test_cross_currency_transfer_converts_at_locked_rate(world):
    bus = world.command_bus()
    a = bus.dispatch(OpenAccount(owner_id=uuid.uuid4(), currency=Currency.USD))
    b = bus.dispatch(OpenAccount(owner_id=uuid.uuid4(), currency=Currency.INR))
    bus.dispatch(DepositMoney(account_id=a, amount=Decimal("100"), source="x"))

    bus.dispatch(InitiateTransfer(from_account_id=a, to_account_id=b, amount=Decimal("100")))
    repo = AccountRepository(world.store)
    assert repo.load(a).balance.amount == Decimal("0.0000")  # 100 USD debited

    _run_saga(world)

    # 100 USD * 83.0 (rate locked at initiation) = 8300 INR
    assert repo.load(b).balance.amount == Decimal("8300.0000")


def test_saga_is_idempotent_on_redelivery(world):
    bus, a, b = _two_accounts(world)
    bus.dispatch(InitiateTransfer(from_account_id=a, to_account_id=b, amount=Decimal("500")))
    repo = AccountRepository(world.store)

    _run_saga(world)
    _run_saga(world)  # duplicate delivery of the same TransferDebited

    assert repo.load(b).balance.amount == Decimal("500.0000")  # credited exactly once
