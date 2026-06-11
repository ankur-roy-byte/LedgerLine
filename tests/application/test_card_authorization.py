"""Authorization → settlement flow tests over in-memory adapters."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from ledgerline.application.ports.authorization_store import AUTH_APPROVED, AUTH_SETTLED, AUTH_VOIDED
from ledgerline.domain.commands import DepositMoney, OpenAccount
from ledgerline.domain.commands.card_commands import (
    ActivateCard,
    IssueCard,
    ReleaseExpiredHold,
    RequestAuthorization,
    SettleAuthorization,
    VoidAuthorization,
)
from ledgerline.domain.exceptions import InvalidAmountError
from ledgerline.domain.value_objects import Currency
from ledgerline.infrastructure.repositories.account_repository import AccountRepository


def _active_card_on_funded_account(world, fund="1000"):
    bus = world.command_bus()
    account_id = bus.dispatch(OpenAccount(owner_id=uuid.uuid4(), currency=Currency.INR))
    bus.dispatch(DepositMoney(account_id=account_id, amount=Decimal(fund), source="x"))
    card_id = bus.dispatch(
        IssueCard(
            account_id=account_id,
            last_four="4242",
            expires_at=datetime.now(timezone.utc) + timedelta(days=365),
        )
    )
    bus.dispatch(ActivateCard(card_id=card_id))
    return bus, account_id, card_id


def test_authorize_holds_then_settle_withdraws(world):
    bus, account_id, card_id = _active_card_on_funded_account(world, fund="1000")
    auth_id, status = bus.dispatch(
        RequestAuthorization(card_id=card_id, merchant="Cafe", amount=Decimal("100"))
    )
    assert status == AUTH_APPROVED
    repo = AccountRepository(world.store)
    acc = repo.load(account_id)
    assert acc.balance.amount == Decimal("1000.0000")  # not yet withdrawn
    assert acc.available.amount == Decimal("900.0000")  # held

    bus.dispatch(SettleAuthorization(auth_id=auth_id, settled_amount=Decimal("100")))
    acc = repo.load(account_id)
    assert acc.balance.amount == Decimal("900.0000")  # settled → withdrawn
    assert acc.available.amount == Decimal("900.0000")  # hold released
    assert world.auths.get(auth_id).status == AUTH_SETTLED


def test_settlement_with_tip_within_cap(world):
    bus, account_id, card_id = _active_card_on_funded_account(world, fund="1000")
    auth_id, _ = bus.dispatch(
        RequestAuthorization(card_id=card_id, merchant="Restaurant", amount=Decimal("100"))
    )
    # 120 is within the 25% over-cap
    bus.dispatch(SettleAuthorization(auth_id=auth_id, settled_amount=Decimal("120")))
    assert AccountRepository(world.store).load(account_id).balance.amount == Decimal("880.0000")


def test_settlement_over_cap_rejected(world):
    bus, _, card_id = _active_card_on_funded_account(world, fund="1000")
    auth_id, _ = bus.dispatch(
        RequestAuthorization(card_id=card_id, merchant="x", amount=Decimal("100"))
    )
    with pytest.raises(InvalidAmountError):
        bus.dispatch(SettleAuthorization(auth_id=auth_id, settled_amount=Decimal("200")))


def test_approved_authorization_schedules_expiry_and_can_be_released(world):
    bus, account_id, card_id = _active_card_on_funded_account(world, fund="1000")
    auth_id, _ = bus.dispatch(
        RequestAuthorization(card_id=card_id, merchant="x", amount=Decimal("100"))
    )
    # an expiry release was scheduled for this authorization
    assert any(
        ct == "ReleaseExpiredHold" and p["auth_id"] == str(auth_id)
        for ct, p, _at in world.scheduler.scheduled
    )
    # firing it (as the dispatcher would) releases the hold
    bus.dispatch(ReleaseExpiredHold(auth_id=auth_id))
    acc = AccountRepository(world.store).load(account_id)
    assert acc.available.amount == Decimal("1000.0000")


def test_void_releases_without_withdrawal(world):
    bus, account_id, card_id = _active_card_on_funded_account(world, fund="1000")
    auth_id, _ = bus.dispatch(
        RequestAuthorization(card_id=card_id, merchant="x", amount=Decimal("100"))
    )
    bus.dispatch(VoidAuthorization(auth_id=auth_id))
    acc = AccountRepository(world.store).load(account_id)
    assert acc.balance.amount == Decimal("1000.0000")
    assert acc.available.amount == Decimal("1000.0000")
    assert world.auths.get(auth_id).status == AUTH_VOIDED
