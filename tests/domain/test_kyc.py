"""KYC state-machine tests (pure domain)."""
from __future__ import annotations

import uuid

import pytest

from ledgerline.domain.aggregates import Customer
from ledgerline.domain.exceptions import InvalidKycTransitionError

pytestmark = pytest.mark.domain


def _customer() -> Customer:
    c = Customer(uuid.uuid4())
    c.register(email="a@example.com", full_name="Ada")
    return c


def test_happy_path_to_verified():
    c = _customer()
    c.submit_kyc_documents(["passport.pdf"])
    assert c.kyc_status == "DOCUMENTS_SUBMITTED"
    c.verify_kyc(verified_by="officer-1")
    assert c.is_kyc_verified


def test_cannot_verify_before_submission():
    c = _customer()
    with pytest.raises(InvalidKycTransitionError):
        c.verify_kyc(verified_by="x")


def test_reject_then_resubmit_cycle():
    c = _customer()
    c.submit_kyc_documents(["a.pdf"])
    c.reject_kyc(reason="blurry")
    assert c.kyc_status == "REJECTED"
    # can submit again straight from REJECTED
    c.submit_kyc_documents(["b.pdf"])
    assert c.kyc_status == "DOCUMENTS_SUBMITTED"


def test_cannot_reject_from_verified():
    c = _customer()
    c.submit_kyc_documents(["a.pdf"])
    c.verify_kyc(verified_by="x")
    with pytest.raises(InvalidKycTransitionError):
        c.reject_kyc(reason="too late")
