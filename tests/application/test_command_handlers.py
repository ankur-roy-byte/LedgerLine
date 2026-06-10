"""Application-layer tests over in-memory adapters (no Postgres/Redis).

These assert that a *command* produces the right *events* and the right published
messages — the contract between the write side and the rest of the system.
"""
from __future__ import annotations

import uuid
from decimal import Decimal

import pytest

from ledgerline.domain.commands import (
    DepositMoney,
    FreezeAccount,
    OpenAccount,
    WithdrawMoney,
)
from ledgerline.domain.exceptions import AccountFrozenError, InsufficientFundsError
from ledgerline.domain.value_objects import Currency
from ledgerline.infrastructure.repositories.account_repository import AccountRepository


def test_open_account_appends_event(world):
    bus = world.command_bus()
    account_id = bus.dispatch(OpenAccount(owner_id=uuid.uuid4(), currency=Currency.INR))

    stream = world.store.load_stream(account_id)
    assert [se.event_type for se in stream] == ["AccountOpened"]


def test_deposit_and_withdraw_change_balance(world):
    bus = world.command_bus()
    account_id = bus.dispatch(OpenAccount(owner_id=uuid.uuid4(), currency=Currency.INR))
    bus.dispatch(DepositMoney(account_id=account_id, amount=Decimal("1000"), source="salary"))
    bus.dispatch(WithdrawMoney(account_id=account_id, amount=Decimal("250"), destination="atm"))

    account = AccountRepository(world.store).load(account_id)
    assert account.balance.amount == Decimal("750.0000")
    assert account.version == 3  # opened + deposited + withdrawn


def test_withdraw_insufficient_funds_raises_and_appends_nothing(world):
    bus = world.command_bus()
    account_id = bus.dispatch(OpenAccount(owner_id=uuid.uuid4(), currency=Currency.INR))
    bus.dispatch(DepositMoney(account_id=account_id, amount=Decimal("100"), source="x"))

    with pytest.raises(InsufficientFundsError):
        bus.dispatch(WithdrawMoney(account_id=account_id, amount=Decimal("500"), destination="atm"))

    # the failed command left no extra event
    assert len(world.store.load_stream(account_id)) == 2


def test_withdraw_from_frozen_account_raises(world):
    bus = world.command_bus()
    account_id = bus.dispatch(OpenAccount(owner_id=uuid.uuid4(), currency=Currency.INR))
    bus.dispatch(DepositMoney(account_id=account_id, amount=Decimal("100"), source="x"))
    bus.dispatch(FreezeAccount(account_id=account_id, reason="review"))

    with pytest.raises(AccountFrozenError):
        bus.dispatch(WithdrawMoney(account_id=account_id, amount=Decimal("10"), destination="atm"))


def test_events_carry_monotonic_global_sequence(world):
    bus = world.command_bus()
    account_id = bus.dispatch(OpenAccount(owner_id=uuid.uuid4(), currency=Currency.USD))
    bus.dispatch(DepositMoney(account_id=account_id, amount=Decimal("5"), source="x"))
    seqs = [se.global_seq for se in world.store.read_all()]
    assert seqs == sorted(seqs)  # monotonic, total order preserved
    assert len(seqs) == 2
