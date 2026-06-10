"""Value-object and policy invariants — pure domain tests."""
from __future__ import annotations

import uuid
from datetime import timedelta
from decimal import Decimal

import pytest

from ledgerline.domain.events import MoneyWithdrawn, TransferDebited
from ledgerline.domain.exceptions import CurrencyMismatchError, InvalidAmountError
from ledgerline.domain.events.base import utcnow
from ledgerline.domain.policies import SuspiciousActivityPolicy
from ledgerline.domain.policies.suspicious_activity import (
    RULE_LARGE_WITHDRAWAL,
    RULE_RAPID_TRANSFERS,
    RULE_ROUND_TRIP,
    TransferObservation,
)
from ledgerline.domain.value_objects import Currency, Money

pytestmark = pytest.mark.domain


# --- Money -------------------------------------------------------------- #
def test_money_quantizes_to_four_places():
    assert Money.of("10.123456", Currency.INR).amount == Decimal("10.1235")


def test_money_rejects_negative():
    with pytest.raises(InvalidAmountError):
        Money(Decimal("-0.01"), Currency.INR)


def test_money_addition_and_subtraction():
    a = Money.of("100", "INR")
    b = Money.of("30", "INR")
    assert a.add(b).amount == Decimal("130.0000")
    assert a.subtract(b).amount == Decimal("70.0000")


def test_money_operators():
    a = Money.of("100", "INR")
    b = Money.of("30", "INR")
    assert (a + b).amount == Decimal("130.0000")
    assert (a - b).amount == Decimal("70.0000")
    assert (a * Decimal("1.5")).amount == Decimal("150.0000")
    assert a.scale("0.5").amount == Decimal("50.0000")


def test_money_blocks_currency_mixing():
    with pytest.raises(CurrencyMismatchError):
        Money.of("100", "INR").add(Money.of("100", "USD"))


def test_money_comparison_requires_same_currency():
    with pytest.raises(CurrencyMismatchError):
        _ = Money.of("100", "INR") < Money.of("100", "USD")


def test_currency_parse_rejects_unknown():
    with pytest.raises(CurrencyMismatchError):
        Currency.parse("XXX")


# --- Suspicious activity policy ---------------------------------------- #
def _policy() -> SuspiciousActivityPolicy:
    return SuspiciousActivityPolicy(
        default_threshold=Decimal("50000"),
        rapid_window=timedelta(seconds=60),
        rapid_count=5,
        round_trip_window=timedelta(hours=24),
    )


def test_large_withdrawal_flagged_over_threshold():
    ev = MoneyWithdrawn(
        aggregate_id=uuid.uuid4(),
        amount=Decimal("50000.01"),
        currency=Currency.INR,
        destination="atm",
    )
    finding = _policy().check_large_withdrawal(ev)
    assert finding is not None
    assert finding.rule == RULE_LARGE_WITHDRAWAL


def test_per_currency_thresholds():
    policy = SuspiciousActivityPolicy(
        large_withdrawal_thresholds={Currency.INR: Decimal("50000"), Currency.USD: Decimal("600")},
        default_threshold=Decimal("50000"),
    )
    inr = MoneyWithdrawn(
        aggregate_id=uuid.uuid4(), amount=Decimal("60000"), currency=Currency.INR, destination="x"
    )
    usd = MoneyWithdrawn(
        aggregate_id=uuid.uuid4(), amount=Decimal("60"), currency=Currency.USD, destination="x"
    )
    assert policy.check_large_withdrawal(inr) is not None  # ₹60,000 flags
    assert policy.check_large_withdrawal(usd) is None  # $60 does not


def test_large_withdrawal_not_flagged_at_threshold():
    ev = MoneyWithdrawn(
        aggregate_id=uuid.uuid4(),
        amount=Decimal("50000"),
        currency=Currency.INR,
        destination="atm",
    )
    assert _policy().check_large_withdrawal(ev) is None


def test_rapid_transfers_flagged_on_fifth_in_window():
    acct = uuid.uuid4()
    now = utcnow()
    prior = [now - timedelta(seconds=s) for s in (10, 20, 30, 40)]  # 4 prior
    ev = TransferDebited(
        aggregate_id=acct,
        transfer_id=uuid.uuid4(),
        counterparty_id=uuid.uuid4(),
        amount=Decimal("100"),
        currency=Currency.INR,
        occurred_at=now,
    )
    finding = _policy().check_rapid_transfers(ev, recent_outbound=prior)
    assert finding is not None
    assert finding.rule == RULE_RAPID_TRANSFERS
    assert finding.metadata["count"] == 5


def test_rapid_transfers_not_flagged_when_spread_out():
    acct = uuid.uuid4()
    now = utcnow()
    prior = [now - timedelta(seconds=s) for s in (70, 140, 210, 280)]  # all outside window
    ev = TransferDebited(
        aggregate_id=acct,
        transfer_id=uuid.uuid4(),
        counterparty_id=uuid.uuid4(),
        amount=Decimal("100"),
        currency=Currency.INR,
        occurred_at=now,
    )
    assert _policy().check_rapid_transfers(ev, recent_outbound=prior) is None


def test_round_trip_flagged_when_amount_returns_to_sender():
    a, b = uuid.uuid4(), uuid.uuid4()
    now = utcnow()
    inbound = [
        TransferObservation(
            transfer_id=uuid.uuid4(),
            from_account_id=b,
            to_account_id=a,
            amount=Decimal("500"),
            at=now - timedelta(hours=1),
        )
    ]
    ev = TransferDebited(
        aggregate_id=a,
        transfer_id=uuid.uuid4(),
        counterparty_id=b,  # sending back to b
        amount=Decimal("500"),
        currency=Currency.INR,
        occurred_at=now,
    )
    finding = _policy().check_round_trip(ev, recent_inbound=inbound)
    assert finding is not None
    assert finding.rule == RULE_ROUND_TRIP
