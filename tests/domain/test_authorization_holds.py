"""Pure tests for funds-held authorization mechanics on the Account."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from ledgerline.domain.aggregates import Account
from ledgerline.domain.exceptions import AuthorizationNotFoundError, InsufficientFundsError
from ledgerline.domain.value_objects import Currency

pytestmark = pytest.mark.domain


def _funded(amount: str = "1000") -> Account:
    acc = Account(uuid.uuid4())
    acc.open(owner_id=uuid.uuid4(), currency=Currency.INR)
    acc.deposit(amount, source="x")
    return acc


def _expiry():
    return datetime.now(timezone.utc) + timedelta(days=7)


def test_hold_reduces_available_but_not_balance():
    acc = _funded("1000")
    auth = uuid.uuid4()
    acc.authorize_hold(auth, "400", _expiry())
    assert acc.balance.amount == Decimal("1000.0000")  # balance unchanged
    assert acc.available.amount == Decimal("600.0000")  # available reduced


def test_authorization_over_available_is_rejected():
    acc = _funded("100")
    with pytest.raises(InsufficientFundsError):
        acc.authorize_hold(uuid.uuid4(), "150", _expiry())


def test_releasing_hold_restores_available():
    acc = _funded("1000")
    auth = uuid.uuid4()
    acc.authorize_hold(auth, "400", _expiry())
    acc.release_hold(auth, reason="voided")
    assert acc.available.amount == Decimal("1000.0000")


def test_release_unknown_hold_raises():
    acc = _funded("1000")
    with pytest.raises(AuthorizationNotFoundError):
        acc.release_hold(uuid.uuid4(), reason="x")


def test_two_holds_stack():
    acc = _funded("1000")
    acc.authorize_hold(uuid.uuid4(), "300", _expiry())
    acc.authorize_hold(uuid.uuid4(), "200", _expiry())
    assert acc.available.amount == Decimal("500.0000")
