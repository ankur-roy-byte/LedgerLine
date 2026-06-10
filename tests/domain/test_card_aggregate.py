"""Pure Card lifecycle tests."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest

from ledgerline.domain.aggregates import Card
from ledgerline.domain.exceptions import InvalidCardStateError

pytestmark = pytest.mark.domain


def _issued() -> Card:
    c = Card(uuid.uuid4())
    c.issue(
        account_id=uuid.uuid4(),
        last_four="4242",
        expires_at=datetime.now(timezone.utc) + timedelta(days=365),
    )
    return c


def test_issue_then_activate():
    c = _issued()
    assert c.status == "INACTIVE"
    c.activate()
    assert c.is_active


def test_lock_unlock_cycle():
    c = _issued()
    c.activate()
    c.lock(reason="lost")
    assert c.status == "LOCKED"
    c.unlock()
    assert c.is_active


def test_cannot_activate_twice():
    c = _issued()
    c.activate()
    with pytest.raises(InvalidCardStateError):
        c.activate()


def test_cannot_act_on_cancelled_card():
    c = _issued()
    c.activate()
    c.cancel()
    assert c.status == "CANCELLED"
    with pytest.raises(InvalidCardStateError):
        c.lock(reason="x")
    with pytest.raises(InvalidCardStateError):
        c.cancel()
