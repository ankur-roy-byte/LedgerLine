"""Domain events — immutable, frozen dataclasses, replayable."""
from __future__ import annotations

from ledgerline.domain.events.account_events import (
    AccountFrozen,
    AccountOpened,
    AccountUnfrozen,
    FundsHeld,
    FundsReleased,
    MoneyDeposited,
    MoneyWithdrawn,
)
from ledgerline.domain.events.base import Event, utcnow
from ledgerline.domain.events.card_events import (
    AuthorizationApproved,
    AuthorizationDeclined,
    AuthorizationRequested,
    AuthorizationSettled,
    AuthorizationVoided,
    CardActivated,
    CardCancelled,
    CardIssued,
    CardLocked,
    CardUnlocked,
)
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
from ledgerline.domain.events.standing_order_events import (
    StandingOrderCancelled,
    StandingOrderCompleted,
    StandingOrderCreated,
    StandingOrderExecuted,
    StandingOrderExecutionFailed,
    StandingOrderPaused,
    StandingOrderResumed,
)
from ledgerline.domain.events.transfer_events import (
    TransferCompleted,
    TransferConverted,
    TransferCredited,
    TransferDebited,
    TransferFailed,
    TransferInitiated,
)

# Registry used by the serializer (event_type string ↔ dataclass).
EVENT_TYPES: dict[str, type[Event]] = {
    cls.__name__: cls
    for cls in (
        AccountOpened,
        MoneyDeposited,
        MoneyWithdrawn,
        AccountFrozen,
        AccountUnfrozen,
        FundsHeld,
        FundsReleased,
        TransferInitiated,
        TransferDebited,
        TransferCredited,
        TransferCompleted,
        TransferFailed,
        TransferConverted,
        CustomerRegistered,
        EmailUpdated,
        PhoneAdded,
        AddressUpdated,
        KycDocumentsSubmitted,
        KycVerified,
        KycRejected,
        KycResubmissionRequested,
        CardIssued,
        CardActivated,
        CardLocked,
        CardUnlocked,
        CardCancelled,
        AuthorizationRequested,
        AuthorizationApproved,
        AuthorizationDeclined,
        AuthorizationSettled,
        AuthorizationVoided,
    )
}

__all__ = [
    "Event",
    "utcnow",
    "EVENT_TYPES",
    "AccountOpened",
    "MoneyDeposited",
    "MoneyWithdrawn",
    "AccountFrozen",
    "AccountUnfrozen",
    "TransferInitiated",
    "TransferDebited",
    "TransferCredited",
    "TransferCompleted",
    "TransferFailed",
    "TransferConverted",
    "CustomerRegistered",
    "EmailUpdated",
    "PhoneAdded",
    "AddressUpdated",
    "KycDocumentsSubmitted",
    "KycVerified",
    "KycRejected",
    "KycResubmissionRequested",
]
