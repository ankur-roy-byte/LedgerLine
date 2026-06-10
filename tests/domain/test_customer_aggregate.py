"""Pure Customer aggregate tests."""
from __future__ import annotations

import uuid

import pytest

from ledgerline.domain.aggregates import Customer
from ledgerline.domain.events.customer_events import CustomerRegistered
from ledgerline.domain.exceptions import AlreadyRegisteredError, NotRegisteredError

pytestmark = pytest.mark.domain


def _registered() -> Customer:
    c = Customer(uuid.uuid4())
    c.register(email="a@example.com", full_name="Ada Lovelace")
    return c


def test_register_records_event_and_bumps_version():
    c = _registered()
    assert c.version == 1
    assert c.is_registered
    assert c.kyc_status == "UNVERIFIED"
    changes = c.pull_changes()
    assert len(changes) == 1 and isinstance(changes[0], CustomerRegistered)


def test_cannot_register_twice():
    c = _registered()
    with pytest.raises(AlreadyRegisteredError):
        c.register(email="b@example.com", full_name="x")


def test_profile_updates_require_registration():
    c = Customer(uuid.uuid4())
    with pytest.raises(NotRegisteredError):
        c.update_email("x@example.com")


def test_profile_updates_accumulate():
    c = _registered()
    c.update_email("new@example.com")
    c.add_phone("+91-99999")
    c.update_address("221B Baker Street")
    assert c.email == "new@example.com"
    assert c.phones == ["+91-99999"]
    assert c.addresses == ["221B Baker Street"]


def test_load_replays_history():
    cid = uuid.uuid4()
    c = _registered()
    events = [c.id and CustomerRegistered(aggregate_id=cid, customer_id=cid, email="z@x.com", full_name="Z")]
    restored = Customer.load(cid, events)
    assert restored.email == "z@x.com" and restored.version == 1
