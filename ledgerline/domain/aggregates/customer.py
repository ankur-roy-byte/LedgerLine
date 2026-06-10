"""The Customer aggregate.

A Customer is a distinct aggregate from Account — different lifecycle, different
invariants. Keeping the boundary small is deliberate: a Customer does not hold a
list of its accounts (that is a projection), and an Account only references a
``customer_id``. Cross-aggregate rules (e.g. "must be KYC-verified to open an
account") are enforced at command time by handlers, not embedded here.

Email uniqueness is a *global* concern and therefore cannot live in the
aggregate (an aggregate never sees other aggregates). It is enforced at the
application layer against a projection plus a DB unique constraint.
"""
from __future__ import annotations

import uuid
from typing import Any, Iterable

from ledgerline.domain.events import Event
from ledgerline.domain.events.customer_events import (
    AddressUpdated,
    CustomerRegistered,
    EmailUpdated,
    KycDocumentsSubmitted,
    KycRejected,
    KycResubmissionRequested,
    KycVerified,
    PhoneAdded,
)
from ledgerline.domain.exceptions import (
    AlreadyRegisteredError,
    DomainError,
    InvalidKycTransitionError,
    NotRegisteredError,
)
from ledgerline.domain.policies.kyc import (
    KYC_DOCUMENTS_SUBMITTED,
    KYC_REJECTED,
    KYC_UNVERIFIED,
    KYC_VERIFIED,
    can_transition,
)


class Customer:
    def __init__(self, customer_id: uuid.UUID) -> None:
        self.id: uuid.UUID = customer_id
        self.email: str | None = None
        self.full_name: str | None = None
        self.kyc_status: str = KYC_UNVERIFIED
        self.phones: list[str] = []
        self.addresses: list[str] = []
        self.version: int = 0
        self.changes: list[Event] = []

    @classmethod
    def load(cls, customer_id: uuid.UUID, events: Iterable[Event]) -> "Customer":
        customer = cls(customer_id)
        for event in events:
            customer.apply(event)
        return customer

    def apply(self, event: Event) -> None:
        match event:
            case CustomerRegistered():
                self.email = event.email
                self.full_name = event.full_name
                self.kyc_status = KYC_UNVERIFIED
            case EmailUpdated():
                self.email = event.email
            case PhoneAdded():
                self.phones = [*self.phones, event.phone]
            case AddressUpdated():
                self.addresses = [*self.addresses, event.address]
            case KycDocumentsSubmitted():
                self.kyc_status = KYC_DOCUMENTS_SUBMITTED
            case KycVerified():
                self.kyc_status = KYC_VERIFIED
            case KycRejected():
                self.kyc_status = KYC_REJECTED
            case KycResubmissionRequested():
                self.kyc_status = KYC_UNVERIFIED
            case _:
                raise DomainError(f"Customer cannot apply {type(event).__name__}")
        self.version += 1

    # --- commands ---
    def register(self, email: str, full_name: str) -> None:
        if self.is_registered:
            raise AlreadyRegisteredError(f"Customer {self.id} already registered")
        self._record(CustomerRegistered(aggregate_id=self.id, customer_id=self.id, email=email, full_name=full_name))

    def update_email(self, email: str) -> None:
        self._require_registered()
        self._record(EmailUpdated(aggregate_id=self.id, customer_id=self.id, email=email))

    def add_phone(self, phone: str) -> None:
        self._require_registered()
        self._record(PhoneAdded(aggregate_id=self.id, customer_id=self.id, phone=phone))

    def update_address(self, address: str) -> None:
        self._require_registered()
        self._record(AddressUpdated(aggregate_id=self.id, customer_id=self.id, address=address))

    # --- KYC ---
    def submit_kyc_documents(self, document_refs: list[str]) -> None:
        self._require_registered()
        self._guard_kyc(KYC_DOCUMENTS_SUBMITTED)
        self._record(
            KycDocumentsSubmitted(aggregate_id=self.id, customer_id=self.id, document_refs=document_refs)
        )

    def verify_kyc(self, verified_by: str) -> None:
        self._require_registered()
        self._guard_kyc(KYC_VERIFIED)
        self._record(KycVerified(aggregate_id=self.id, customer_id=self.id, verified_by=verified_by))

    def reject_kyc(self, reason: str) -> None:
        self._require_registered()
        self._guard_kyc(KYC_REJECTED)
        self._record(KycRejected(aggregate_id=self.id, customer_id=self.id, reason=reason))

    def request_kyc_resubmission(self, reason: str) -> None:
        self._require_registered()
        self._guard_kyc(KYC_UNVERIFIED)
        self._record(
            KycResubmissionRequested(aggregate_id=self.id, customer_id=self.id, reason=reason)
        )

    @property
    def is_kyc_verified(self) -> bool:
        return self.kyc_status == KYC_VERIFIED

    # --- repository protocol ---
    def pull_changes(self) -> list[Event]:
        changes, self.changes = self.changes, []
        return changes

    @property
    def is_registered(self) -> bool:
        return self.version > 0

    def to_snapshot(self) -> dict[str, Any]:
        return {
            "email": self.email,
            "full_name": self.full_name,
            "kyc_status": self.kyc_status,
            "phones": list(self.phones),
            "addresses": list(self.addresses),
        }

    # --- internals ---
    def _record(self, event: Event) -> None:
        self.apply(event)
        self.changes.append(event)

    def _require_registered(self) -> None:
        if not self.is_registered:
            raise NotRegisteredError(f"Customer {self.id} is not registered")

    def _guard_kyc(self, target: str) -> None:
        if not can_transition(self.kyc_status, target):
            raise InvalidKycTransitionError(f"Illegal KYC transition {self.kyc_status} -> {target}")

    def __repr__(self) -> str:
        return f"Customer(id={self.id}, v={self.version}, kyc={self.kyc_status})"
