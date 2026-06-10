"""Pure aggregate tests — no Postgres, no Redis, no Flask. Run in milliseconds.

These are the most important tests in the project: they prove the business
invariants hold using nothing but the domain package.
"""
from __future__ import annotations

import uuid
from decimal import Decimal

import pytest

from ledgerline.domain.aggregates import Account
from ledgerline.domain.events import (
    AccountOpened,
    MoneyDeposited,
    MoneyWithdrawn,
)
from ledgerline.domain.exceptions import (
    AccountFrozenError,
    AccountNotFrozenError,
    AlreadyOpenedError,
    InsufficientFundsError,
    InvalidAmountError,
    NotOpenedError,
)
from ledgerline.domain.value_objects import Currency

pytestmark = pytest.mark.domain


def _open_account(currency: Currency = Currency.INR) -> Account:
    acc = Account(uuid.uuid4())
    acc.open(owner_id=uuid.uuid4(), currency=currency)
    return acc


def test_open_records_account_opened_and_bumps_version():
    acc = Account(uuid.uuid4())
    owner = uuid.uuid4()

    acc.open(owner_id=owner, currency=Currency.INR)

    assert acc.version == 1
    assert acc.is_open
    assert acc.balance.is_zero()
    changes = acc.pull_changes()
    assert len(changes) == 1
    assert isinstance(changes[0], AccountOpened)
    assert changes[0].owner_id == owner
    # pull_changes clears the buffer
    assert acc.pull_changes() == []


def test_cannot_open_twice():
    acc = _open_account()
    with pytest.raises(AlreadyOpenedError):
        acc.open(owner_id=uuid.uuid4(), currency=Currency.INR)


def test_operations_require_open_account():
    acc = Account(uuid.uuid4())
    with pytest.raises(NotOpenedError):
        acc.deposit("100", source="atm")


def test_deposit_then_withdraw_updates_balance():
    acc = _open_account()
    acc.deposit("1000.00", source="salary")
    acc.withdraw("250.50", destination="atm")

    assert acc.balance.amount == Decimal("749.5000")
    types = [type(e).__name__ for e in acc.pull_changes()]
    assert types == ["AccountOpened", "MoneyDeposited", "MoneyWithdrawn"]


def test_withdraw_more_than_balance_is_rejected():
    acc = _open_account()
    acc.deposit("100", source="x")
    with pytest.raises(InsufficientFundsError):
        acc.withdraw("100.01", destination="atm")
    # the rejected command recorded no event
    assert [type(e).__name__ for e in acc.changes] == ["AccountOpened", "MoneyDeposited"]


@pytest.mark.parametrize("bad", ["0", "-1", "-0.0001"])
def test_non_positive_amounts_rejected(bad):
    acc = _open_account()
    with pytest.raises(InvalidAmountError):
        acc.deposit(bad, source="x")


def test_frozen_account_cannot_withdraw():
    acc = _open_account()
    acc.deposit("500", source="x")
    acc.freeze(reason="fraud review")
    with pytest.raises(AccountFrozenError):
        acc.withdraw("10", destination="atm")
    # deposits to a frozen account are still allowed (you can pay in)
    acc.deposit("10", source="x")
    assert acc.balance.amount == Decimal("510.0000")


def test_unfreeze_requires_frozen():
    acc = _open_account()
    with pytest.raises(AccountNotFrozenError):
        acc.unfreeze()
    acc.freeze(reason="x")
    acc.unfreeze()
    assert acc.is_frozen is False


def test_double_freeze_rejected():
    acc = _open_account()
    acc.freeze(reason="x")
    with pytest.raises(AccountFrozenError):
        acc.freeze(reason="again")


def test_load_replays_history_without_recording_changes():
    acc_id = uuid.uuid4()
    owner = uuid.uuid4()
    history = [
        AccountOpened(aggregate_id=acc_id, owner_id=owner, currency=Currency.USD),
        MoneyDeposited(aggregate_id=acc_id, amount=Decimal("300"), currency=Currency.USD, source="x"),
        MoneyWithdrawn(
            aggregate_id=acc_id, amount=Decimal("100"), currency=Currency.USD, destination="y"
        ),
    ]

    acc = Account.load(acc_id, history)

    assert acc.version == 3
    assert acc.balance.amount == Decimal("200.0000")
    assert acc.currency == Currency.USD
    # replay must NOT produce uncommitted changes
    assert acc.changes == []


def test_snapshot_roundtrip():
    acc = _open_account(Currency.EUR)
    acc.deposit("1234.5678", source="x")
    snap = acc.to_snapshot()

    restored = Account.from_snapshot(acc.id, snap, version=acc.version)

    assert restored.balance.amount == acc.balance.amount
    assert restored.currency == Currency.EUR
    assert restored.version == acc.version
    assert restored.changes == []


def test_transfer_debit_and_credit_move_balance():
    a = _open_account()
    a.deposit("1000", source="x")
    a.pull_changes()
    tid = uuid.uuid4()
    other = uuid.uuid4()

    a.debit_for_transfer(transfer_id=tid, amount="400", to_account_id=other)
    assert a.balance.amount == Decimal("600.0000")

    b = _open_account()
    b.credit_for_transfer(transfer_id=tid, amount="400", from_account_id=a.id, currency="INR")
    assert b.balance.amount == Decimal("400.0000")


def test_refund_allowed_even_when_frozen():
    a = _open_account()
    a.deposit("1000", source="x")
    a.debit_for_transfer(transfer_id=uuid.uuid4(), amount="400", to_account_id=uuid.uuid4())
    a.freeze(reason="locked mid-transfer")

    # compensation must still go through
    a.refund_for_transfer(transfer_id=uuid.uuid4(), amount="400", to_account_id=uuid.uuid4())
    assert a.balance.amount == Decimal("1000.0000")
