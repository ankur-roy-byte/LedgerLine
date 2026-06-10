"""Builds the ``customer_profiles`` read model.

Folds every Customer event (registration, profile edits, KYC transitions) into a
single row. Idempotent via ``last_event_seq``.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from ledgerline.application.ports.event_store import StoredEvent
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
from ledgerline.infrastructure.db.models import CustomerProfileModel

_KYC_STATUS = {
    "KycDocumentsSubmitted": "DOCUMENTS_SUBMITTED",
    "KycVerified": "VERIFIED",
    "KycRejected": "REJECTED",
    "KycResubmissionRequested": "UNVERIFIED",
}


class CustomerProfileProjector:
    name = "customer_profiles"
    handles = {
        "CustomerRegistered",
        "EmailUpdated",
        "PhoneAdded",
        "AddressUpdated",
        "KycDocumentsSubmitted",
        "KycVerified",
        "KycRejected",
        "KycResubmissionRequested",
    }

    def apply(self, session: Session, se: StoredEvent) -> None:
        event = se.event
        now = datetime.now(timezone.utc)

        if isinstance(event, CustomerRegistered):
            if session.get(CustomerProfileModel, event.aggregate_id) is None:
                session.add(
                    CustomerProfileModel(
                        customer_id=event.aggregate_id,
                        email=event.email,
                        full_name=event.full_name,
                        kyc_status="UNVERIFIED",
                        phones=[],
                        addresses=[],
                        registered_at=event.occurred_at,
                        updated_at=now,
                        last_event_seq=se.global_seq,
                    )
                )
            return

        row = session.get(CustomerProfileModel, event.aggregate_id)
        if row is None or row.last_event_seq >= se.global_seq:
            return  # missing parent or already applied

        if isinstance(event, EmailUpdated):
            row.email = event.email
        elif isinstance(event, PhoneAdded):
            row.phones = [*(row.phones or []), event.phone]
        elif isinstance(event, AddressUpdated):
            row.addresses = [*(row.addresses or []), event.address]
        elif isinstance(
            event, (KycDocumentsSubmitted, KycVerified, KycRejected, KycResubmissionRequested)
        ):
            row.kyc_status = _KYC_STATUS[se.event_type]

        row.last_event_seq = se.global_seq
        row.updated_at = now
