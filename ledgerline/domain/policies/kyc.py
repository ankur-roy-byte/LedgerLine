"""KYC state machine — a pure transition table.

    UNVERIFIED ──submit──▶ DOCUMENTS_SUBMITTED ──verify──▶ VERIFIED
        ▲                          │
        │ resubmission             └──reject──▶ REJECTED ──submit──▶ DOCUMENTS_SUBMITTED
        └──────────────────────────────────────────────┘

The aggregate validates every KYC event against this table before recording it,
so an illegal transition can never be appended to the stream.
"""
from __future__ import annotations

KYC_UNVERIFIED = "UNVERIFIED"
KYC_DOCUMENTS_SUBMITTED = "DOCUMENTS_SUBMITTED"
KYC_VERIFIED = "VERIFIED"
KYC_REJECTED = "REJECTED"

# target_status -> set of statuses it may be reached from
KYC_TRANSITIONS: dict[str, set[str]] = {
    KYC_DOCUMENTS_SUBMITTED: {KYC_UNVERIFIED, KYC_REJECTED},
    KYC_VERIFIED: {KYC_DOCUMENTS_SUBMITTED},
    KYC_REJECTED: {KYC_DOCUMENTS_SUBMITTED},
    KYC_UNVERIFIED: {KYC_REJECTED},  # admin-requested resubmission
}


def can_transition(current: str, target: str) -> bool:
    return current in KYC_TRANSITIONS.get(target, set())
